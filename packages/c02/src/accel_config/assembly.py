"""Module registry and assembly: plan first, then instantiate in build order.

``assemble`` works in two phases:

1. **Plan** (``plan_assembly``): resolve the dependency graph, resolve the
   configuration, check the baseline rule (baseline.py), module enablement,
   provider selection and capability flags, and resolve every entrypoint.
   Every problem is collected and raised as one ``ConfigError``. Nothing is
   instantiated in this phase.
2. **Instantiate**: call each enabled module's factory in build order as
   ``factory(config_section, ports)``. ``ports`` maps each required (and each
   available optional) capability to the instance that provides it.

Failures are ``ContractError``s. A factory that raises anything else is
reported as ``internal.error`` naming the module and the exception type; the
original exception is chained but its text is not copied.
"""

from __future__ import annotations

import importlib
import inspect
import logging
import sys
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import Any, Callable, Mapping

from accel_contracts import ContractError

from .baseline import BaselineRequirement, baseline_requirements
from .capabilities import DEFAULT_PROVIDER, ProviderSpec, select_provider
from .config import Config, ConfigSnapshot
from .errors import ConfigError, Problem, raise_if
from .lock import DependencyLock, ModulePaths, Resolution, lock_from_resolution, resolve_solution

logger = logging.getLogger("accel_config")

Factory = Callable[[Mapping[str, Any], Mapping[str, Any]], Any]
HealthCheck = Callable[..., Any]
IMPORT_DIRS = ("src", "mocks")  # added to sys.path for modules that are not installed


class ModuleRegistry:
    """Factories registered in code. They take precedence over manifest entrypoints.

    Use it to plug in a module that is not importable by entrypoint, or a
    test double. An instance holds its own registrations; there is no global
    registry.
    """

    def __init__(self) -> None:
        self._entries: dict[tuple[str, str], tuple[Factory, HealthCheck | None]] = {}

    def register(self, module_id: str, factory: Factory, *, provider: str = DEFAULT_PROVIDER,
                 health: HealthCheck | None = None) -> None:
        """Register ``factory(config_section, ports)`` for a module and provider name."""
        if not callable(factory) or (health is not None and not callable(health)):
            raise ConfigError("invalid registration", [Problem(
                "entrypoint_invalid", "factory and health must be callable", key=module_id)])
        if (module_id, provider) in self._entries:
            raise ConfigError("invalid registration", [Problem(
                "duplicate_registration",
                f"module {module_id} provider {provider!r} is already registered",
                key=module_id)])
        self._entries[(module_id, provider)] = (factory, health)

    def lookup(self, module_id: str, provider: str) -> tuple[Factory, HealthCheck | None] | None:
        """``(factory, health)`` registered for the module and provider, or None."""
        return self._entries.get((module_id, provider))

    def registered(self) -> list[tuple[str, str]]:
        """Every registered ``(module_id, provider)`` pair, sorted."""
        return sorted(self._entries)


def load_entrypoint(spec: str) -> Any:
    """Import ``package.module:attribute`` (dotted attributes allowed).

    Raises ``ValueError`` describing what is wrong; the caller adds file and key.
    """
    module_name, _, attribute = spec.partition(":")
    if not module_name or not attribute:
        raise ValueError(f"{spec!r} is not of the form package.module:attribute")
    try:
        target: Any = importlib.import_module(module_name)
    except Exception as exc:  # an import may fail in any way; never let it escape untyped
        raise ValueError(f"cannot import {module_name!r} ({type(exc).__name__})") from exc
    for part in attribute.split("."):
        if not hasattr(target, part):
            raise ValueError(f"{module_name!r} has no attribute {attribute!r}")
        target = getattr(target, part)
    return target


def _make_importable(directory: Path) -> None:
    """Add the ``src`` and ``mocks`` folders of a module directory to ``sys.path`` (if present)."""
    for name in IMPORT_DIRS:
        candidate = str((directory / name).resolve())
        if (directory / name).is_dir() and candidate not in sys.path:
            sys.path.append(candidate)


@dataclass(frozen=True)
class PlannedModule:
    """One module in the build plan. ``factory``, ``health`` and ``provider`` are empty when disabled."""

    module_id: str
    version: str
    enabled: bool
    provider: str
    provides: tuple[str, ...]
    requires: tuple[str, ...]
    optional_requires: tuple[str, ...]
    factory: Factory | None  # None for a disabled module
    health: HealthCheck | None


@dataclass(frozen=True)
class AssemblyPlan:
    """Everything needed to instantiate, checked. Produced without side effects on modules."""

    resolution: Resolution
    config: ConfigSnapshot
    lock: DependencyLock
    modules: tuple[PlannedModule, ...]  # build order
    providers: Mapping[str, str]  # capability -> module id (including disabled modules)
    baseline: tuple[BaselineRequirement, ...] = ()  # what the baseline rule required, and why

    def to_dict(self) -> dict[str, Any]:
        """JSON-ready summary of the plan, as printed by ``accel assemble``."""
        return {
            "solution": {"id": self.config.solution_id, "version": self.config.solution_version},
            "build_order": [m.module_id for m in self.modules],
            "modules": {m.module_id: {"version": m.version, "enabled": m.enabled,
                                      "provider": m.provider, "provides": list(m.provides)}
                        for m in self.modules},
            "capabilities": dict(sorted(self.providers.items())),
            "baseline": [r.to_dict() for r in self.baseline],
            "warnings": [w.to_dict() for w in self.resolution.warnings],
        }


def plan_assembly(solution: Path | str, modules: ModulePaths,
                  config: ConfigSnapshot | None = None, *,
                  registry: ModuleRegistry | None = None,
                  config_file: Path | str | None = None,
                  env: Mapping[str, str] | None = None,
                  add_import_paths: bool = True) -> AssemblyPlan:
    """Check that a solution can be assembled. Instantiates nothing.

    With ``add_import_paths`` the ``src`` and ``mocks`` directories of each
    module directory are appended to ``sys.path`` so entrypoints of modules
    that are not installed can be imported.
    """
    resolution = resolve_solution(solution, modules)
    sol = resolution.solution
    if config is None:
        config = Config.from_resolution(resolution, config_file=config_file, env=env)
    elif (config.solution_id, config.solution_version) != (sol.id, sol.version):
        raise ConfigError("configuration belongs to another solution", [Problem(
            "config_mismatch", f"snapshot is for {config.solution_id} {config.solution_version}",
            file=sol.file, key="id")])
    registry = registry or ModuleRegistry()
    problems: list[Problem] = []
    providers = resolution.providers()
    enabled = {module_id: config.module_enabled(module_id) for module_id in resolution.order}

    # A policy entry for an unknown module is an error, not a no-op, so a misspelt id is caught here.
    for module_id in sorted(config.get("policies.modules", {})):
        if module_id not in resolution.modules:
            problems.append(Problem(
                "module_unknown", "policy names a module that is not part of the solution; "
                f"modules: {', '.join(sorted(resolution.modules))}",
                file=sol.file, key=f"policies.modules.{module_id}"))

    # Baseline rule (baseline.py). This is the single enforcement point: assemble() and
    # assemble --check both come through here. The floor is code; configuration only adds.
    baseline = baseline_requirements(providers, enabled, config.baseline_capabilities)
    for requirement in baseline:
        capability = requirement.capability
        owner = providers.get(capability)
        if owner is None:
            problems.append(Problem(
                "baseline_missing", f"no module of the solution provides baseline capability "
                f"{capability!r}: {requirement.reason}", file=sol.file, key="modules"))
        elif not enabled[owner]:
            problems.append(Problem(
                "baseline_missing", f"baseline capability {capability!r} is provided by "
                f"{owner}, which is disabled ({requirement.reason})", file=sol.file,
                key=f"policies.modules.{owner}.enabled"))

    planned: list[PlannedModule] = []
    for module_id in resolution.order:
        info = resolution.modules[module_id]
        base = dict(module_id=module_id, version=info.version, enabled=enabled[module_id],
                    provides=tuple(sorted(info.provides)), requires=tuple(sorted(info.requires)),
                    optional_requires=tuple(sorted(info.optional_requires)))
        if not enabled[module_id]:
            planned.append(PlannedModule(provider="", factory=None, health=None, **base))
            continue
        for capability in sorted(info.requires):
            owner = providers[capability]
            if not enabled[owner]:
                problems.append(Problem(
                    "module_disabled", f"{module_id} requires {capability!r}, provided by "
                    f"{owner}, which is disabled", file=sol.file,
                    key=f"policies.modules.{owner}.enabled"))
        spec, found = select_provider(info, sol.entry(module_id), sol.file)
        problems.extend(found)
        if spec is None:
            continue
        factory, health, found = _resolve_callables(info.file, info.directory, spec, registry,
                                                    add_import_paths)
        problems.extend(found)
        planned.append(PlannedModule(provider=spec.name, factory=factory, health=health, **base))

    # Problems are collected across all modules and raised together, so one run reports them all.
    raise_if(problems, f"solution {sol.id} cannot be assembled")
    return AssemblyPlan(resolution, config, lock_from_resolution(resolution), tuple(planned),
                        MappingProxyType(providers), baseline)


def _resolve_callables(file: str, directory: Path, spec: ProviderSpec, registry: ModuleRegistry,
                       add_import_paths: bool
                       ) -> tuple[Factory | None, HealthCheck | None, list[Problem]]:
    registered = registry.lookup(spec.module_id, spec.name)
    if registered is not None:
        return registered[0], registered[1], []
    # A registered factory needs no import, so the module directory is put on sys.path only when an
    # entrypoint has to be loaded from the manifest.
    if add_import_paths:
        _make_importable(directory)
    key = "" if spec.name == DEFAULT_PROVIDER else f"providers.{spec.name}."
    problems: list[Problem] = []
    loaded: list[Any] = []
    for member, text in (("entrypoint", spec.entrypoint), ("health", spec.health)):
        try:
            target = load_entrypoint(text)
        except ValueError as exc:
            problems.append(Problem("entrypoint_invalid", str(exc), file=file, key=key + member))
            target = None
        else:
            if not callable(target):
                problems.append(Problem(
                    "entrypoint_invalid", f"{text!r} is not callable; "
                    + ("an entrypoint must be a factory taking (config_section, ports)"
                       if member == "entrypoint" else "a health entry must be a callable"),
                    file=file, key=key + member))
                target = None
        loaded.append(target)
    return loaded[0], loaded[1], problems


def _capability_error(kind: str, message: str, capability: str) -> ConfigError:
    return ConfigError("capability is not available", [Problem(kind, message, key=capability)],
                       code="capability.unsupported")


class Assembly:
    """The instantiated solution. ``get(capability)`` returns the providing instance."""

    def __init__(self, plan: AssemblyPlan, instances: Mapping[str, Any]) -> None:
        self._plan = plan
        self._instances = MappingProxyType(dict(instances))

    @property
    def plan(self) -> AssemblyPlan:
        """The checked plan this assembly was built from."""
        return self._plan

    @property
    def config(self) -> ConfigSnapshot:
        """The resolved configuration snapshot, with secrets redacted in its safe views."""
        return self._plan.config

    @property
    def lock(self) -> DependencyLock:
        """The dependency lock computed for this solution."""
        return self._plan.lock

    @property
    def order(self) -> tuple[str, ...]:
        """Ids of the instantiated modules, in the order they were built."""
        return tuple(m.module_id for m in self._plan.modules if m.enabled)

    def capabilities(self) -> list[str]:
        """Capabilities that can be requested (disabled modules excluded)."""
        return sorted(c for c, owner in self._plan.providers.items() if owner in self._instances)

    def get(self, capability: str) -> Any:
        """Instance providing ``capability``. Raises ``capability.unsupported`` if the
        capability is unknown or its module is disabled."""
        owner = self._plan.providers.get(capability)
        if owner is None:
            raise _capability_error(
                "capability_unsupported", f"no module of solution {self.config.solution_id} "
                f"provides {capability!r}; available: {', '.join(self.capabilities())}",
                capability)
        if owner not in self._instances:
            raise _capability_error(
                "module_disabled", f"{capability!r} is provided by {owner}, which is disabled "
                f"(policies.modules.{owner}.enabled)", capability)
        return self._instances[owner]

    def module(self, module_id: str) -> Any:
        """Instance of one module, by id."""
        if module_id not in self._instances:
            known = module_id in self._plan.resolution.modules
            raise _capability_error(
                "module_disabled" if known else "module_unknown",
                f"module {module_id} is disabled" if known
                else f"module {module_id} is not part of the solution", module_id)
        return self._instances[module_id]

    def health(self) -> dict[str, Any]:
        """Call each module's health entry and aggregate.

        A health entry is called with the module instance when it accepts a
        positional argument, otherwise without arguments. It is healthy
        unless it raises, returns ``False``, or returns a mapping whose
        ``status`` is not ``"ok"``. Overall status: ``ok`` or ``degraded``.
        """
        report: dict[str, Any] = {}
        for planned in self._plan.modules:
            if not planned.enabled:
                report[planned.module_id] = {"status": "disabled"}
                continue
            report[planned.module_id] = _check_health(planned.health,
                                                      self._instances[planned.module_id])
        healthy = all(entry["status"] in ("ok", "disabled") for entry in report.values())
        return {"status": "ok" if healthy else "degraded", "modules": report}


def _check_health(check: HealthCheck | None, instance: Any) -> dict[str, Any]:
    if check is None:
        return {"status": "ok", "detail": "no health entry registered"}
    try:
        result = check(instance) if _takes_argument(check) else check()
    except Exception as exc:  # health checks must never break the aggregate
        return {"status": "failed", "detail": f"health entry raised {type(exc).__name__}"}
    if result is False:
        return {"status": "failed"}
    if isinstance(result, Mapping) and "status" in result:
        status = "ok" if result["status"] == "ok" else "failed"
        return {"status": status, "detail": str(result["status"])}
    return {"status": "ok"}


def _takes_argument(check: HealthCheck) -> bool:
    """True when the health callable accepts at least one positional argument."""
    try:
        parameters = inspect.signature(check).parameters.values()
    except (TypeError, ValueError):
        return False
    return any(p.kind in (p.POSITIONAL_ONLY, p.POSITIONAL_OR_KEYWORD, p.VAR_POSITIONAL)
               for p in parameters)


def assemble(solution: Path | str, modules_dir: ModulePaths,
             config: ConfigSnapshot | None = None, *,
             registry: ModuleRegistry | None = None,
             config_file: Path | str | None = None,
             env: Mapping[str, str] | None = None,
             add_import_paths: bool = True) -> Assembly:
    """Assemble a solution: plan, then instantiate every enabled module in build order.

    ``config`` is a snapshot from ``Config.resolve``; when omitted it is
    resolved here from ``config_file`` and ``env``.
    """
    plan = plan_assembly(solution, modules_dir, config, registry=registry,
                         config_file=config_file, env=env, add_import_paths=add_import_paths)
    instances: dict[str, Any] = {}
    for planned in plan.modules:
        if not planned.enabled or planned.factory is None:
            logger.info("module %s is disabled; not instantiated", planned.module_id)
            continue
        # Build order puts every provider of a required capability before its consumer, so the
        # lookup below cannot miss. The plan has already checked that these providers are enabled.
        ports = {capability: instances[plan.providers[capability]]
                 for capability in planned.requires}
        # An optional capability is passed only when its provider was built earlier. A missing one
        # is not an error; the module must cope without it.
        for capability in planned.optional_requires:
            owner = plan.providers.get(capability)
            if owner in instances:
                ports[capability] = instances[owner]
        try:
            instances[planned.module_id] = planned.factory(
                plan.config.section(planned.module_id), MappingProxyType(ports))
        except ContractError:
            # A factory that already raised a typed error keeps it, with its code and details.
            raise
        except Exception as exc:
            # Only the exception type is reported. The message is not copied, because it is not known
            # to be safe to show; the original exception is still chained for debugging.
            raise ContractError(
                "internal.error",
                f"module {planned.module_id} (provider {planned.provider}) failed to start: "
                f"{type(exc).__name__}", source_module=planned.module_id) from exc
        logger.info("module %s %s instantiated (provider %s)", planned.module_id,
                    planned.version, planned.provider)
    return Assembly(plan, instances)
