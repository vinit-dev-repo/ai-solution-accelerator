"""C02-03: dependency resolution and the lockfile, driven by fixtures c02-03 (non-baseline cases)."""

from __future__ import annotations

import pytest
import yaml
from accel_contracts import validate

from accel_config import ConfigError, create_lock, resolve_solution
from conftest import FIXTURES, PACKAGE_DIR, load_json

pytestmark = pytest.mark.task("C02-03")

TASK_DIR = FIXTURES / "c02-03"
CASES_DIR = TASK_DIR / "cases"
# baseline-* cases are checked by test_c02_03_baseline.py (they need the assembly plan).
RESOLUTION_CASES = sorted(p.name for p in CASES_DIR.iterdir()
                          if p.is_dir() and not p.name.startswith("baseline-"))


def test_c02_own_manifest_fixture_matches_module_yaml() -> None:
    fixture = load_json(TASK_DIR / "valid" / "module-manifest.c02.json")
    assert fixture["schema"] == "module-manifest"
    assert validate("module-manifest", fixture["data"]) == []
    module_yaml = yaml.safe_load((PACKAGE_DIR / "module.yaml").read_text(encoding="utf-8"))
    assert fixture["data"] == module_yaml


def test_invalid_manifest_fixture_is_rejected() -> None:
    fixture = load_json(TASK_DIR / "invalid" / "module-manifest.bad-range.json")
    assert fixture["schema"] == "module-manifest"
    issues = validate("module-manifest", fixture["data"])
    assert issues, "a requirement that is not a version range must be rejected"


@pytest.mark.parametrize("name", RESOLUTION_CASES)
def test_resolution_case(name: str) -> None:
    case = CASES_DIR / name
    expected = load_json(case / "expected.json")
    solution = case / "solution.yaml"
    modules = case / "modules"
    if expected["ok"]:
        resolution = resolve_solution(solution, modules)
        assert list(resolution.order) == expected["build_order"]
        assert [list(wave) for wave in create_lock(solution, modules).waves()] == expected["waves"]
        assert sorted({w.kind for w in resolution.warnings}) == sorted(
            expected.get("warning_kinds", []))
        lock_fixture = case / "expected.lock.json"
        if lock_fixture.is_file():
            assert create_lock(solution, modules).to_json() == lock_fixture.read_text(
                encoding="utf-8")
    else:
        with pytest.raises(ConfigError) as caught:
            resolve_solution(solution, modules)
        assert caught.value.kinds() == sorted(expected["error_kinds"]), caught.value
