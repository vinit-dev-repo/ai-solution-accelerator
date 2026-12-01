"""C02-01: solution manifest loading and the environment override syntax (fixtures c02-01)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from accel_contracts import validate

from accel_config import ConfigError, load_solution, read_environment
from conftest import FIXTURES, load_json

pytestmark = pytest.mark.task("C02-01")

TASK_DIR = FIXTURES / "c02-01"
VALID = sorted((TASK_DIR / "valid").glob("*.json"))
INVALID = sorted((TASK_DIR / "invalid").glob("*.json"))
CASES = load_json(TASK_DIR / "cases" / "env-overrides.json")

EXPECTED_INVALID_KINDS = {
    "solution-manifest.missing-environment.json": {"schema_invalid"},
    "solution-manifest.plaintext-credential.json": {"plaintext_credential"},
    "solution-manifest.unpinned-module.json": {"schema_invalid"},
}


@pytest.mark.parametrize("path", VALID, ids=lambda p: p.name)
def test_valid_fixture_matches_schema(path: Path) -> None:
    document = load_json(path)
    assert document["schema"] == "solution-manifest"
    assert validate("solution-manifest", document["data"]) == []


@pytest.mark.parametrize("path", VALID, ids=lambda p: p.name)
def test_valid_fixture_loads_as_solution(path: Path, tmp_path: Path) -> None:
    target = tmp_path / "solution.json"
    target.write_text(json.dumps(load_json(path)["data"]), encoding="utf-8")
    solution = load_solution(target)
    assert solution.id == "support-demo"


@pytest.mark.parametrize("path", INVALID, ids=lambda p: p.name)
def test_invalid_fixture_is_rejected(path: Path, tmp_path: Path) -> None:
    document = load_json(path)
    assert validate("solution-manifest", document["data"]), "schema must reject this"
    target = tmp_path / "solution.json"
    target.write_text(json.dumps(document["data"]), encoding="utf-8")
    with pytest.raises(ConfigError) as caught:
        load_solution(target)
    assert set(caught.value.kinds()) == EXPECTED_INVALID_KINDS[path.name]


@pytest.mark.parametrize("case", CASES["cases"], ids=lambda c: c["name"])
def test_env_override_case(case: dict) -> None:
    schemas = {CASES["section"]: CASES["schema"]}
    overrides, problems = read_environment({case["variable"]: case["text"]}, schemas, {})
    if "problem" in case:
        assert overrides == []
        assert [p.kind for p in problems] == [case["problem"]]
        assert problems[0].file == "environment"
        return
    assert problems == []
    assert len(overrides) == 1
    assert overrides[0].section == CASES["section"]
    assert list(overrides[0].path) == case["path"]
    assert overrides[0].value == case["value"]
