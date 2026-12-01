"""Capability discovery and provider selection (C02-04).

Discovery is **static**: everything is read from module manifests, nothing is
probed at run time.

* Which module provides a capability comes from ``provides`` in the manifests
  (``Resolution.providers()``).
* A module may offer several *providers* (implementations). They are declared
  in the manifest under ``providers`` (an extension the open ModuleManifest
  schema allows)::

      providers:
        default:                       # optional; the manifest entrypoint
          capabilities: [ingest, ocr]  # capability flags this provider supports
        mock:
          entrypoint: accel_k01_mocks:create
          health: accel_k01_mocks:health   # optional
          capabilities: {ingest: true, ocr: false}

  ``capabilities`` is a list of flag names or a map of flag name to boolean.
  ``default`` always exists; without a declaration it supports no flags.
* The solution picks one with ``provider:`` on its module entry and states
  the flags it needs with ``capabilities:``. A flag the chosen provider does
  not declare fails with ``capability.unsupported`` before anything is
  instantiated.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping

from .documents import SolutionEntry
from .errors import Problem
from .lock import ModuleInfo

DEFAULT_PROVIDER = "default"


@dataclass(frozen=True)
class ProviderSpec:
    """One provider of one module, with its entrypoint, health entry and the flags it supports."""

    module_id: str
    name: str
    entrypoint: str
    health: str
    capabilities: frozenset[str]


def _flags(raw: Any) -> frozenset[str] | None:
    """Flag names from a manifest value. Returns None when the value has an unsupported shape."""
    if raw is None:
        return frozenset()
    if isinstance(raw, list) and all(isinstance(item, str) for item in raw):
        return frozenset(raw)
    if isinstance(raw, Mapping) and all(isinstance(v, bool) for v in raw.values()):
        return frozenset(str(name) for name, on in raw.items() if on)
    return None


def discover_providers(info: ModuleInfo) -> tuple[dict[str, ProviderSpec], list[Problem]]:
    """Providers a module declares, keyed by name. ``default`` is always present."""
    manifest = info.manifest
    problems: list[Problem] = []
    declared = manifest.get("providers", {})
    if not isinstance(declared, Mapping):
        problems.append(Problem("manifest_invalid", "must be a mapping of provider name to "
                                "provider declaration", file=info.file, key="providers"))
        declared = {}
    found: dict[str, ProviderSpec] = {}
    for name in sorted({DEFAULT_PROVIDER, *map(str, declared)}):
        raw = declared.get(name) or {}
        key = f"providers.{name}"
        if not isinstance(raw, Mapping):
            problems.append(Problem("manifest_invalid", "must be a mapping",
                                    file=info.file, key=key))
            continue
        # A provider that does not name its own entrypoint or health entry uses the module's.
        entrypoint = raw.get("entrypoint", manifest["entrypoint"])
        health = raw.get("health", manifest["health"])
        flags = _flags(raw.get("capabilities"))
        if not isinstance(entrypoint, str) or not isinstance(health, str):
            problems.append(Problem("manifest_invalid", "entrypoint and health must be strings",
                                    file=info.file, key=key))
            continue
        if flags is None:
            problems.append(Problem(
                "manifest_invalid", "must be a list of flag names or a map of flag name to "
                "boolean", file=info.file, key=f"{key}.capabilities"))
            continue
        found[name] = ProviderSpec(info.module_id, name, entrypoint, health, flags)
    return found, problems


def select_provider(info: ModuleInfo, entry: SolutionEntry | None,
                    solution_file: str) -> tuple[ProviderSpec | None, list[Problem]]:
    """Choose the provider the solution asks for and check the flags it needs."""
    providers, problems = discover_providers(info)
    if problems:
        return None, problems
    wanted = (entry.provider if entry is not None else None) or DEFAULT_PROVIDER
    where = f"modules[{entry.index}]" if entry is not None else None
    spec = providers.get(wanted)
    if spec is None:
        return None, [Problem(
            "provider_unknown",
            f"module {info.module_id} has no provider {wanted!r}; "
            f"declared providers: {', '.join(sorted(providers))} ({info.file})",
            file=solution_file, key=f"{where}.provider")]
    # Fail closed: a provider that lacks a requested flag is refused, never used with the flag ignored.
    missing = sorted(set(entry.capabilities) - spec.capabilities) if entry is not None else []
    if missing:
        return None, [Problem(
            "capability_unsupported",
            f"provider {spec.name!r} of module {info.module_id} does not support "
            f"{', '.join(missing)}; it supports: "
            f"{', '.join(sorted(spec.capabilities)) or 'no capability flags'} ({info.file})",
            file=solution_file, key=f"{where}.capabilities")]
    return spec, []
