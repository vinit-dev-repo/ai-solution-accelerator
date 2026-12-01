"""C02 as a module: the entrypoint and health entry named in ``module.yaml``."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping

from .baseline import unconditional_floor
from .paths import own_config_schema_path, policies_schema_path


@dataclass(frozen=True)
class CompositionService:
    """What ``config.composition`` gives a consumer: C02's own settings.

    ``baseline_capabilities`` is the unconditional floor followed by what the
    configuration adds. The conditional ``ai.guardrails`` rule depends on the
    solution's modules and is reported by ``assemble --check`` instead.
    """

    baseline_capabilities: tuple[str, ...]


def create(config: Mapping[str, Any], ports: Mapping[str, Any]) -> CompositionService:
    """Factory: ``(config_section, ports) -> CompositionService``."""
    added = [str(item) for item in config.get("baseline_capabilities", ())]
    floor = unconditional_floor()
    return CompositionService(floor + tuple(c for c in added if c not in floor))


def health() -> dict[str, str]:
    """Healthy when C02's own schema files are present."""
    present = own_config_schema_path().is_file() and policies_schema_path().is_file()
    return {"status": "ok" if present else "schema files missing"}
