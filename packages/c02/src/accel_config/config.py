"""Typed configuration loader (C02-02) and the immutable ``ConfigSnapshot``.

Precedence, lowest first::

    defaults  <  project file  <  environment

* **defaults**: the ``default`` keywords of each section's JSON Schema.
* **project file**: the project config file (one top-level key per module id)
  for module sections; the solution manifest for ``policies`` and
  ``credentials``.
* **environment**: ``ACCEL__<SECTION>__<KEY>...`` variables (see ``env.py``).

Configuration is static in v0.1: it is resolved once and never mutated.
"""

from __future__ import annotations

import copy
import json
import logging
import os
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import Any, Mapping

from .documents import path_to_key, read_document
from .env import ENV_FILE, read_environment, variable_name
from .errors import ConfigError, Problem
from .limits import Limits
from .lock import ModulePaths, Resolution, resolve_solution
from .paths import own_config_schema_path, policies_schema_path
from .redaction import find_plaintext_secrets, redact
from .schemautil import Schema, check_schema, defaults_from_schema, normalise, validate_section

logger = logging.getLogger("accel_config")

OWN_SECTION = "C02"
POLICIES = "policies"
CREDENTIALS = "credentials"
RESERVED_SECTIONS = (POLICIES, CREDENTIALS)
LAYERS = ("default", "file", "environment")  # lowest precedence first

_CREDENTIALS_SCHEMA: Schema = {
    "type": "object",
    "additionalProperties": {
        "$ref": "https://accelerator.example/contracts/v0/common.schema.json#/$defs/SecretRef"
    },
}


@dataclass(frozen=True)
class Origin:
    """Where a value came from: the layer and the file or variable that set it."""

    layer: str  # one of LAYERS
    source: str

    def to_dict(self) -> dict[str, str]:
        """``{"layer": ..., "source": ...}`` for JSON output."""
        return {"layer": self.layer, "source": self.source}


def _freeze(value: Any) -> Any:
    """Read-only copy: mappings become ``MappingProxyType`` and lists become tuples."""
    if isinstance(value, Mapping):
        return MappingProxyType({key: _freeze(item) for key, item in value.items()})
    if isinstance(value, (list, tuple)):
        return tuple(_freeze(item) for item in value)
    return value


def _thaw(value: Any) -> Any:
    """Mutable copy of a frozen value, for building plain dicts and lists."""
    if isinstance(value, Mapping):
        return {key: _thaw(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_thaw(item) for item in value]
    return value


@dataclass(frozen=True, eq=False, repr=False)
class ConfigSnapshot:
    """Resolved configuration. Immutable; ``repr`` and ``to_safe_dict`` are redacted."""

    solution_id: str
    solution_version: str
    environment: str
    sections: Mapping[str, Mapping[str, Any]]  # module id -> settings
    policies: Mapping[str, Any]
    credentials: Mapping[str, str]  # name -> secret:// reference
    limits: Limits
    _provenance: Mapping[str, Origin]
    _schemas: Mapping[str, Schema]

    def section(self, module_id: str) -> Mapping[str, Any]:
        """Settings of one module. Raises ``ConfigError`` for an unknown module."""
        if module_id not in self.sections:
            raise ConfigError("unknown configuration section", [Problem(
                "section_unknown", f"no section {module_id!r}; known sections: "
                f"{', '.join(sorted(self.sections))}", key=module_id)])
        return self.sections[module_id]

    def _root(self, name: str) -> Any:
        if name == POLICIES:
            return self.policies
        if name == CREDENTIALS:
            return self.credentials
        return self.sections.get(name)

    def get(self, key: str, default: Any = None) -> Any:
        """Look up a dotted key such as ``K01.retry.max_delay`` or ``policies.max_attempts``."""
        head, *rest = key.split(".")
        value = self._root(head)
        for part in rest:
            if not isinstance(value, Mapping) or part not in value:
                return default
            value = value[part]
        return default if value is None else value

    def provenance(self, key: str) -> Origin | None:
        """Origin of a dotted key; a key inside a list or object reports its container."""
        parts = key.split(".")
        while parts:
            origin = self._provenance.get(".".join(parts))
            if origin is not None:
                return origin
            parts.pop()
        return None

    def provenance_map(self) -> dict[str, dict[str, str]]:
        """Every recorded key with its origin, sorted by key, for JSON output."""
        return {key: origin.to_dict() for key, origin in sorted(self._provenance.items())}

    def module_enabled(self, module_id: str) -> bool:
        """``policies.modules.<id>.enabled``; a module is enabled unless set to false."""
        return self.get(f"{POLICIES}.modules.{module_id}.enabled", True) is not False

    def flag(self, name: str, default: bool = False) -> bool:
        """Feature flag ``policies.feature_flags.<name>``."""
        value = self.get(f"{POLICIES}.feature_flags.{name}")
        return value if isinstance(value, bool) else default

    @property
    def baseline_capabilities(self) -> tuple[str, ...]:
        """Capabilities the configuration adds to the baseline floor (``C02.baseline_capabilities``)."""
        return tuple(self.sections[OWN_SECTION].get("baseline_capabilities", ()))

    def to_dict(self) -> dict[str, Any]:
        """Plain, unredacted copy. Holds secret references, never secret values."""
        return {
            "solution": {"id": self.solution_id, "version": self.solution_version,
                         "environment": self.environment},
            POLICIES: _thaw(self.policies),
            CREDENTIALS: _thaw(self.credentials),
            "modules": {name: _thaw(section) for name, section in sorted(self.sections.items())},
        }

    def to_safe_dict(self) -> dict[str, Any]:
        """Like ``to_dict`` with every sensitive value redacted. Safe to print and log."""
        raw = self.to_dict()
        return {
            "solution": raw["solution"],
            POLICIES: redact(raw[POLICIES], self._schemas[POLICIES]),
            CREDENTIALS: redact(raw[CREDENTIALS], self._schemas[CREDENTIALS]),
            "modules": {name: redact(section, self._schemas[name])
                        for name, section in raw["modules"].items()},
        }

    def __repr__(self) -> str:
        return f"ConfigSnapshot({json.dumps(self.to_safe_dict(), sort_keys=True)})"

    __str__ = __repr__


# ------------------------------------------------------------------------- merging

def _forget(provenance: dict[tuple[str, ...], Origin], path: tuple[str, ...]) -> None:
    for known in [p for p in provenance if p[:len(path)] == path]:
        del provenance[known]


def _overlay(target: dict[str, Any], source: Mapping[str, Any], prefix: tuple[str, ...],
             origin: Origin, provenance: dict[tuple[str, ...], Origin]) -> None:
    """Merge ``source`` over ``target``. Objects merge key by key; anything else
    (including lists) replaces the lower value as a whole."""
    for key, value in source.items():
        path = prefix + (str(key),)
        if isinstance(value, Mapping):
            if not isinstance(target.get(key), dict):
                _forget(provenance, path)
                target[key] = {}
                if not value:
                    provenance[path] = origin
            _overlay(target[key], value, path, origin, provenance)
        else:
            _forget(provenance, path)
            target[key] = copy.deepcopy(_thaw(value))
            provenance[path] = origin


def _nest(path: tuple[str, ...], value: Any) -> dict[str, Any]:
    for key in reversed(path):
        value = {key: value}
    return value


def _load_schema(path: Path, owner_file: str, owner_key: str | None,
                 problems: list[Problem]) -> Schema | None:
    if not path.is_file():
        problems.append(Problem("config_schema_missing",
                                f"config schema not found: {path.as_posix()}",
                                file=owner_file, key=owner_key))
        return None
    try:
        schema = read_document(path)
    except ConfigError as exc:
        problems.extend(exc.problems)
        return None
    wrong = check_schema(schema)
    if wrong:
        problems.append(Problem("config_schema_invalid", wrong, file=path.as_posix()))
        return None
    return schema


class Config:
    """Entry point of the loader: ``Config.resolve(...)`` returns a ``ConfigSnapshot``."""

    @staticmethod
    def resolve(solution: Path | str, modules: ModulePaths, *,
                config_file: Path | str | None = None,
                env: Mapping[str, str] | None = None) -> ConfigSnapshot:
        """Resolve the configuration of a solution.

        ``modules`` is one path or several: module directories or manifest
        files, as accepted by the C01 ``deps`` tool. ``env`` defaults to
        ``os.environ``. Raises ``ConfigError`` listing every problem found.
        """
        return Config.from_resolution(resolve_solution(solution, modules),
                                      config_file=config_file, env=env)

    @staticmethod
    def from_resolution(resolution: Resolution, *, config_file: Path | str | None = None,
                        env: Mapping[str, str] | None = None) -> ConfigSnapshot:
        """Build the snapshot from an already resolved solution (same rules as ``resolve``).

        Problems are collected through all five steps and raised together as one ``ConfigError``.
        """
        env = os.environ if env is None else env
        solution = resolution.solution
        problems: list[Problem] = []

        # 1. One schema per section. Module sections are built first; C02 and policies use the
        # schemas shipped with C02 unless the manifest of C02 names its own.
        schemas: dict[str, Schema] = {}
        schema_files: dict[str, str] = {}
        for module_id, info in resolution.modules.items():
            if normalise(module_id) in (normalise(POLICIES), normalise(CREDENTIALS)):
                problems.append(Problem(
                    "section_name_conflict",
                    f"module id {module_id!r} collides with a reserved section name",
                    file=info.file, key="module_id"))
                continue
            path = info.directory / str(info.manifest["config_schema"])
            schema = _load_schema(path, info.file, "config_schema", problems)
            if schema is not None:
                schemas[module_id], schema_files[module_id] = schema, path.as_posix()
        for name, path in ((OWN_SECTION, own_config_schema_path()),
                           (POLICIES, policies_schema_path())):
            if name in schemas:
                continue  # C02 is part of the solution: its manifest names the schema
            schema = _load_schema(path, path.as_posix(), None, problems)
            if schema is not None:
                schemas[name], schema_files[name] = schema, path.as_posix()
        schemas[CREDENTIALS], schema_files[CREDENTIALS] = _CREDENTIALS_SCHEMA, solution.file
        taken: dict[str, str] = {}
        for name in schemas:
            other = taken.setdefault(normalise(name), name)
            if other != name:
                problems.append(Problem(
                    "section_name_conflict",
                    f"sections {other!r} and {name!r} cannot be told apart in environment "
                    "variable names", file=solution.file, key="modules"))

        # 2. The file layer.
        file_values: dict[str, Mapping[str, Any]] = {POLICIES: solution.policies,
                                                    CREDENTIALS: solution.credentials}
        file_sources = {POLICIES: solution.file, CREDENTIALS: solution.file}
        config_name = Path(config_file).as_posix() if config_file is not None else None
        if config_file is not None:
            try:
                document = read_document(config_file)
            except ConfigError as exc:
                problems.extend(exc.problems)
                document = {}
            if document is None:
                document = {}
            if not isinstance(document, Mapping):
                problems.append(Problem("config_invalid",
                                        "must be a mapping of module id to settings",
                                        file=config_name))
                document = {}
            for name, section in document.items():
                name = str(name)
                if name in RESERVED_SECTIONS:
                    problems.append(Problem(
                        "config_invalid", f"{name} are set in the solution manifest "
                        f"({solution.file}), not in the project config file",
                        file=config_name, key=name))
                elif name not in schemas and name not in resolution.modules:
                    problems.append(Problem(
                        "section_unknown", "no module with this id is part of the solution; "
                        f"modules: {', '.join(sorted(resolution.modules))}",
                        file=config_name, key=name))
                elif not isinstance(section, Mapping):
                    problems.append(Problem("config_invalid", "must be a mapping of settings",
                                            file=config_name, key=name))
                else:
                    file_values[name], file_sources[name] = section, str(config_name)

        # 3. defaults < file.
        values: dict[str, dict[str, Any]] = {}
        provenance: dict[tuple[str, ...], Origin] = {}
        for name, schema in schemas.items():
            values[name] = {}
            _overlay(values[name], defaults_from_schema(schema), (name,),
                     Origin("default", schema_files[name]), provenance)
            if name in file_values:
                _overlay(values[name], file_values[name], (name,),
                         Origin("file", file_sources[name]), provenance)

        # 4. < environment.
        overrides, env_problems = read_environment(env, schemas, values,
                                                   key_hints=resolution.modules)
        problems.extend(env_problems)
        for override in overrides:
            _overlay(values[override.section], _nest(override.path, override.value),
                     (override.section,), Origin("environment", override.variable), provenance)

        # 5. Validate every section; collect everything.
        for name, schema in schemas.items():
            # Reserved sections come from the manifest, so their problems point there.
            fallback = solution.file if name in RESERVED_SECTIONS else (
                config_name or schema_files[name])
            # A plaintext credential is reported once, as a secret problem. Schema errors on the same
            # path are skipped below so the same mistake is not listed twice.
            secret_paths = set(find_plaintext_secrets(values[name], schema))
            for path in sorted(secret_paths, key=str):
                file = _source(provenance, (name, *map(str, path)), fallback)
                problems.append(Problem(
                    "plaintext_credential",
                    "holds a literal value where a secret:// reference is required",
                    file=file, key=path_to_key((name, *path))))
            for path, keyword, message in validate_section(schema, values[name]):
                if path in secret_paths:
                    continue
                key = path_to_key((name, *path))
                if keyword == "required":
                    hint = "" if name == CREDENTIALS else (
                        f"; set it in the project file or with "
                        f"{variable_name(name, map(str, path))}")
                    problems.append(Problem("config_missing", message + hint,
                                            file=fallback, key=key))
                else:
                    file = _source(provenance, (name, *map(str, path)), fallback)
                    problems.append(Problem("config_invalid", message, file=file, key=key))

        # Limits come from the policies section. They are read only when every section is already
        # valid, so their errors are not mixed in with unrelated problems.
        limits: Limits | None = None
        if not problems:
            try:
                limits = Limits.from_policies(values[POLICIES])
            except ConfigError as exc:
                problems.extend(Problem(p.kind, p.message, solution.file, p.key)
                                for p in exc.problems)
        if problems or limits is None:
            raise ConfigError(f"configuration of solution {solution.id} is invalid", problems)

        snapshot = ConfigSnapshot(
            solution_id=solution.id,
            solution_version=solution.version,
            environment=solution.environment,
            sections=_freeze({name: section for name, section in values.items()
                              if name not in RESERVED_SECTIONS}),
            policies=_freeze(values[POLICIES]),
            credentials=_freeze(values[CREDENTIALS]),
            limits=limits,
            _provenance=MappingProxyType({".".join(path): origin
                                          for path, origin in provenance.items()}),
            _schemas=MappingProxyType(dict(schemas)),
        )
        logger.info("configuration resolved: solution=%s environment=%s sections=%d",
                    snapshot.solution_id, snapshot.environment, len(snapshot.sections))
        # repr() is redacted, so this debug line never writes a secret value to the log.
        logger.debug("resolved configuration: %r", snapshot)
        return snapshot


def _source(provenance: Mapping[tuple[str, ...], Origin], path: tuple[str, ...],
            fallback: str) -> str:
    """File (or environment variable) that set the value at ``path``."""
    while path:
        origin = provenance.get(path)
        if origin is not None:
            if origin.layer == "environment":
                return f"{ENV_FILE} variable {origin.source}"
            return origin.source
        path = path[:-1]
    return fallback
