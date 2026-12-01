"""Mock providers shipped with C02 for scaffolds and tests. Not for production.

``contracts_core`` stands in for C01 in a scaffolded solution. ``mock_module``
and ``mock_health`` are a generic factory and health entry: any module whose
manifest names them can be assembled without a real implementation. Their
entrypoints are importable from the installed package, so manifests that use
them need no extra import paths.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Mapping

import accel_contracts


@dataclass(frozen=True)
class ContractsCore:
    """Gives modules the C01 binding through the ``contracts.core`` port."""

    version: str = accel_contracts.__version__

    def validate(self, schema_name: str, data: Any) -> list[Any]:
        return accel_contracts.validate(schema_name, data)

    def schema_names(self) -> list[str]:
        return accel_contracts.schema_names()


def contracts_core(config: Mapping[str, Any], ports: Mapping[str, Any]) -> ContractsCore:
    return ContractsCore()


def contracts_core_health() -> dict[str, str]:
    return {"status": "ok" if accel_contracts.schema_names() else "no schemas"}


@dataclass(frozen=True)
class MockModule:
    """Records what it was built with. Does no work."""

    settings: tuple[str, ...] = field(default_factory=tuple)  # config keys it received
    ports: tuple[str, ...] = field(default_factory=tuple)  # capability names it received


def mock_module(config: Mapping[str, Any], ports: Mapping[str, Any]) -> MockModule:
    return MockModule(tuple(sorted(config)), tuple(sorted(ports)))


def mock_health(module: MockModule) -> dict[str, str]:
    return {"status": "ok"}
