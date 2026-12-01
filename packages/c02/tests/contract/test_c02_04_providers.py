"""C02-04: static capability discovery and provider selection (fixtures c02-04)."""

from __future__ import annotations

from pathlib import Path

import pytest
from accel_contracts import validate

from accel_config import SolutionEntry, discover_providers, select_provider
from accel_config.lock import ModuleInfo
from conftest import FIXTURES, load_json

pytestmark = pytest.mark.task("C02-04")

TASK_DIR = FIXTURES / "c02-04"
CASE = load_json(TASK_DIR / "cases" / "provider-selection.json")


def _info(providers: dict) -> ModuleInfo:
    manifest = {
        "manifest_version": "0.1.0", "module_id": "K01", "version": "0.1.0",
        "provides": {"knowledge.ingest": "0.1.0"}, "requires": {},
        "config_schema": "config.schema.json", "entrypoint": "c02_testmods:create",
        "health": "c02_testmods:health", "license": "Proprietary", "providers": providers,
    }
    return ModuleInfo("K01", "0.1.0", manifest, Path("K01/module.yaml"), "0" * 64)


def test_valid_fixture_matches_schema() -> None:
    fixture = load_json(TASK_DIR / "valid" / "module-manifest.with-providers.json")
    assert validate("module-manifest", fixture["data"]) == []


def test_invalid_fixture_is_rejected() -> None:
    fixture = load_json(TASK_DIR / "invalid" / "module-manifest.empty-provides.json")
    assert validate("module-manifest", fixture["data"])


def test_fixture_providers_discovered() -> None:
    providers, problems = discover_providers(_info(CASE["providers"]))
    assert problems == []
    assert sorted(providers) == ["bare", "default", "mock"]
    assert providers["default"].entrypoint == "c02_testmods:create"  # manifest entrypoint
    assert providers["mock"].capabilities == frozenset({"ingest"})  # false flags are not supported
    assert providers["bare"].capabilities == frozenset()


@pytest.mark.parametrize("case", CASE["cases"], ids=lambda c: c["name"])
def test_provider_selection_case(case: dict) -> None:
    entry_data = case["entry"]
    entry = SolutionEntry("K01", "0.1.0", entry_data.get("provider"),
                          tuple(entry_data.get("capabilities", [])), 0)
    spec, problems = select_provider(_info(CASE["providers"]), entry, "solution.yaml")
    if "problem" in case:
        assert spec is None
        assert [p.kind for p in problems] == [case["problem"]]
        return
    assert problems == []
    assert spec is not None
    assert spec.name == case["provider"]
    assert spec.entrypoint == case["entrypoint"]
