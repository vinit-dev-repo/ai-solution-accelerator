"""Dependency resolution and the lockfile (C02-03).

Graph and version logic live in ``accel_contract_tools`` (C01-08); this module
wraps them and adds the ``DependencyLock``: exact module versions, a sha256
digest of every module manifest, the build order and the waves.

The digest is taken over the *parsed* manifest in canonical JSON (sorted
keys, no insignificant whitespace, UTF-8), so re-formatting a manifest or
changing its line endings is not drift, while any change of content is.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable, Mapping

from accel_contract_tools.deps import Issue, check_solution, load_modules
from accel_contract_tools.registry import ContractToolError, SchemaSet

from .documents import Solution, load_solution, read_document
from .errors import ConfigError, Problem

LOCK_VERSION = "0.1.0"
ModulePaths = Path | str | Iterable[Path | str]


def _paths(modules: ModulePaths) -> list[Path]:
    if isinstance(modules, (str, Path)):
        return [Path(modules)]
    return [Path(item) for item in modules]


def manifest_digest(manifest: Any) -> str:
    """sha256 of the canonical JSON form of a parsed manifest."""
    canonical = json.dumps(manifest, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _problem(issue: Issue) -> Problem:
    return Problem(issue.kind, issue.message, file=issue.file,
                   key=issue.path or issue.capability or issue.module)


@dataclass(frozen=True)
class ModuleInfo:
    """One resolved module: its manifest and where it was found."""

    module_id: str
    version: str
    manifest: Mapping[str, Any]
    path: Path
    sha256: str

    @property
    def file(self) -> str:
        """Path of the manifest file, with forward slashes."""
        return self.path.as_posix()

    @property
    def directory(self) -> Path:
        """Folder of the manifest; module-relative paths such as the config schema start here."""
        return self.path.parent

    @property
    def provides(self) -> Mapping[str, str]:
        """Capabilities this module provides, from the manifest."""
        return self.manifest["provides"]

    @property
    def requires(self) -> Mapping[str, str]:
        """Capabilities this module needs from other modules, from the manifest."""
        return self.manifest["requires"]

    @property
    def optional_requires(self) -> Mapping[str, str]:
        """Capabilities this module can use when present; empty when the manifest omits them."""
        return self.manifest.get("optional_requires", {})


@dataclass(frozen=True)
class Resolution:
    """The modules a solution resolves to, in build order."""

    solution: Solution
    modules: Mapping[str, ModuleInfo]  # keyed by module id, in build order
    order: tuple[str, ...]
    waves: Mapping[str, int]
    warnings: tuple[Problem, ...]

    def providers(self) -> dict[str, str]:
        """Static capability discovery: capability name -> providing module id."""
        return {capability: module_id
                for module_id in self.order
                for capability in sorted(self.modules[module_id].provides)}


def resolve_solution(solution: Solution | Path | str, modules: ModulePaths,
                     strict: bool = False) -> Resolution:
    """Resolve a solution against a pool of module manifests.

    Listed modules are pinned; unlisted transitive dependencies are added
    (an error with ``strict=True``). Raises ``ConfigError`` for a cycle
    (``dependency_cycle``), ``incompatible_version``, ``ambiguous_provider``,
    ``duplicate_provider``, ``missing_capability`` and the other findings of
    the C01 dependency check.
    """
    if not isinstance(solution, Solution):
        solution = load_solution(solution)
    paths = _paths(modules)
    try:
        report = check_solution(solution.path, paths, strict=strict)
        pool, _ = load_modules(paths, SchemaSet())
    except ContractToolError as exc:
        raise ConfigError("cannot read module manifests",
                          [Problem("unreadable", str(exc))]) from exc
    if not report.ok or report.lock is None or report.order is None or report.waves is None:
        raise ConfigError(f"solution {solution.file} cannot be resolved",
                          [_problem(issue) for issue in report.errors])
    infos: dict[str, ModuleInfo] = {}
    for module_id in report.order:
        # The report names one version per module; the manifest file for that exact version is
        # looked up in the pool, so the digest is taken from the file that was resolved.
        version = report.lock[module_id]
        found =next(m for m in pool if m.module_id == module_id and str(m.version) == version)
        manifest = read_document(Path(found.file))
        infos[module_id] = ModuleInfo(module_id, version, manifest, Path(found.file),
                                      manifest_digest(manifest))
    return Resolution(solution, infos, tuple(report.order), dict(report.waves),
                      tuple(_problem(issue) for issue in report.warnings))


@dataclass(frozen=True)
class LockedModule:
    """One module row of a lock: its version, the digest of its manifest, and its wave."""

    module_id: str
    version: str
    manifest_sha256: str
    wave: int


@dataclass(frozen=True)
class DependencyLock:
    """The deployable artifact: exactly which modules, at which content, in which order."""

    solution_id: str
    solution_version: str
    modules: tuple[LockedModule, ...]  # sorted by module id
    build_order: tuple[str, ...]
    lock_version: str = LOCK_VERSION

    def module(self, module_id: str) -> LockedModule | None:
        """The locked row for a module id, or None when the lock does not list it."""
        return next((m for m in self.modules if m.module_id == module_id), None)

    def waves(self) -> list[list[str]]:
        """Module ids grouped by wave; wave 0 first, ids sorted inside a wave."""
        count = 1 + max((m.wave for m in self.modules), default=-1)
        return [sorted(m.module_id for m in self.modules if m.wave == wave)
                for wave in range(count)]

    def to_dict(self) -> dict[str, Any]:
        """JSON-ready form of the lock; the same shape ``from_dict`` reads back."""
        return {
            "lock_version": self.lock_version,
            "solution": {"id": self.solution_id, "version": self.solution_version},
            "modules": {m.module_id: {"version": m.version,
                                      "manifest_sha256": m.manifest_sha256,
                                      "wave": m.wave}
                        for m in self.modules},
            "build_order": list(self.build_order),
            "waves": self.waves(),
        }

    def to_json(self) -> str:
        """Deterministic text: sorted keys, two-space indent, one trailing newline."""
        return json.dumps(self.to_dict(), indent=2, sort_keys=True, ensure_ascii=False) + "\n"

    def write(self, path: Path | str) -> None:
        """Write ``to_json`` to a file. Newlines are always LF, so Windows and Linux produce the same bytes."""
        Path(path).write_text(self.to_json(), encoding="utf-8", newline="\n")

    @classmethod
    def from_dict(cls, data: Any, file: str | None = None) -> "DependencyLock":
        """Read a lock from parsed JSON. A missing or malformed member raises ``lock_invalid``."""
        # Any structural error is reported as one lock_invalid problem, never as a raw traceback.
        try:
            modules = tuple(sorted(
                (LockedModule(str(module_id), str(entry["version"]),
                              str(entry["manifest_sha256"]), int(entry["wave"]))
                 for module_id, entry in data["modules"].items()),
                key=lambda m: m.module_id))
            return cls(str(data["solution"]["id"]), str(data["solution"]["version"]), modules,
                       tuple(str(m) for m in data["build_order"]), str(data["lock_version"]))
        except (KeyError, TypeError, ValueError, AttributeError) as exc:
            raise ConfigError("lockfile is malformed", [Problem(
                "lock_invalid", f"missing or malformed member ({type(exc).__name__})",
                file=file)]) from exc

    @classmethod
    def load(cls, path: Path | str) -> "DependencyLock":
        """Read a lock file (JSON or YAML) and check it with ``from_dict``."""
        return cls.from_dict(read_document(path), Path(path).as_posix())


def lock_from_resolution(resolution: Resolution) -> DependencyLock:
    """Build the lock that describes a resolution: versions, manifest digests, waves and build order."""
    modules =tuple(sorted(
        (LockedModule(info.module_id, info.version, info.sha256, resolution.waves[info.module_id])
         for info in resolution.modules.values()),
        key=lambda m: m.module_id))
    return DependencyLock(resolution.solution.id, resolution.solution.version, modules,
                          resolution.order)


def create_lock(solution: Solution | Path | str, modules: ModulePaths,
                strict: bool = False) -> DependencyLock:
    """Resolve the solution and return its lock."""
    return lock_from_resolution(resolve_solution(solution, modules, strict=strict))


def lock_drift(lock: DependencyLock, solution: Solution | Path | str, modules: ModulePaths,
               lock_file: str | None = None) -> list[Problem]:
    """Compare a lock with what the solution resolves to now. Empty list = no drift."""
    if lock.lock_version != LOCK_VERSION:
        return [Problem("lock_drift", f"lock_version {lock.lock_version!r} is not supported; "
                        f"this tool writes {LOCK_VERSION}", file=lock_file, key="lock_version")]
    resolution = resolve_solution(solution, modules)
    current = lock_from_resolution(resolution)
    problems: list[Problem] = []

    def drift(key: str, message: str) -> None:
        problems.append(Problem("lock_drift", message, file=lock_file, key=key))

    if (lock.solution_id, lock.solution_version) != (current.solution_id, current.solution_version):
        drift("solution", f"lock is for solution {lock.solution_id} {lock.solution_version}, "
              f"the manifest is {current.solution_id} {current.solution_version}")
    for module_id in sorted({m.module_id for m in lock.modules + current.modules}):
        locked, now = lock.module(module_id), current.module(module_id)
        key = f"modules.{module_id}"
        if locked is None:
            drift(key, f"module {module_id} is now part of the solution but is not locked")
        elif now is None:
            drift(key, f"module {module_id} is locked but no longer part of the solution")
        elif locked.version != now.version:
            drift(f"{key}.version", f"locked {locked.version}, resolved {now.version}")
        elif locked.manifest_sha256 != now.manifest_sha256:
            drift(f"{key}.manifest_sha256", "manifest content changed since the lock was "
                  f"created ({resolution.modules[module_id].file})")
        elif locked.wave != now.wave:
            drift(f"{key}.wave", f"locked wave {locked.wave}, resolved wave {now.wave}")
    if not problems and lock.build_order != current.build_order:
        drift("build_order", "build order differs from the resolved order")
    return problems


def verify_lock(lock: DependencyLock | Path | str, solution: Solution | Path | str,
                modules: ModulePaths) -> None:
    """Raise ``ConfigError`` (code ``resource.conflict``) if the lock has drifted."""
    lock_file = None
    if not isinstance(lock, DependencyLock):
        lock_file = Path(lock).as_posix()
        lock = DependencyLock.load(lock)
    problems = lock_drift(lock, solution, modules, lock_file)
    if problems:
        raise ConfigError("lock does not match the solution and module manifests", problems,
                          code="resource.conflict")
