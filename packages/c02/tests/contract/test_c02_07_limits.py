"""C02-07: feature flags, runtime limits and module policies (fixtures c02-07)."""

from __future__ import annotations

import json

import pytest
from accel_contracts import ContractError, validate

from accel_config import Config, ConfigError, Limits, load_solution
from conftest import FIXTURES, Tree, load_json

pytestmark = pytest.mark.task("C02-07")

TASK_DIR = FIXTURES / "c02-07"
CASE = load_json(TASK_DIR / "cases" / "limits.json")


def test_valid_fixture_matches_schema() -> None:
    fixture = load_json(TASK_DIR / "valid" / "solution-manifest.disabled-module-and-limits.json")
    assert validate("solution-manifest", fixture["data"]) == []


def test_invalid_fixture_is_rejected(tmp_path) -> None:
    fixture = load_json(TASK_DIR / "invalid" / "solution-manifest.policies-as-list.json")
    assert validate("solution-manifest", fixture["data"])
    target = tmp_path / "solution.json"
    target.write_text(json.dumps(fixture["data"]), encoding="utf-8")
    with pytest.raises(ConfigError):
        load_solution(target)


def test_limits_are_the_max_policies() -> None:
    limits = Limits.from_policies(CASE["policies"])
    assert dict(limits) == CASE["limits"]
    assert "require_sensitive_write_approval" not in limits


@pytest.mark.parametrize("check", CASE["checks"],
                         ids=lambda c: f"{c['name']}={c['value']}")
def test_enforce(check: dict) -> None:
    limits = Limits.from_policies(CASE["policies"])
    if "error" in check:
        with pytest.raises(ContractError) as caught:
            limits.enforce(check["name"], check["value"])
        assert caught.value.code == check["error"]
        return
    assert limits.enforce(check["name"], check["value"]) == check["remaining"]


@pytest.mark.parametrize("policies", CASE["invalid_policies"], ids=lambda p: next(iter(p)))
def test_invalid_policies_fail_configuration(tree: Tree, policies: dict) -> None:
    tree.module("C01", "contracts.core")
    solution = tree.solution(["C01"], policies=policies)
    with pytest.raises(ConfigError):
        Config.resolve(solution, tree.modules_dir, env={})


def test_disabled_module_and_limits_resolve(tree: Tree) -> None:
    tree.module("C01", "contracts.core")
    tree.module("K01", "knowledge.ingest", requires={"contracts.core": "^0.1.0"})
    fixture = load_json(TASK_DIR / "valid" / "solution-manifest.disabled-module-and-limits.json")
    solution = tree.solution([m["id"] for m in fixture["data"]["modules"]],
                             policies=fixture["data"]["policies"])
    snapshot = Config.resolve(solution, tree.modules_dir, env={})
    assert snapshot.module_enabled("K01") is False
    assert snapshot.module_enabled("C01") is True
    assert snapshot.flag("beta_search") is True
    assert snapshot.flag("missing_flag", default=False) is False
    assert dict(snapshot.limits) == {"max_agent_steps": 10, "max_attempts": 2}


def test_enforce_unknown_limit_fails_closed() -> None:
    limits = Limits.from_policies(CASE["policies"])
    with pytest.raises(ConfigError) as caught:
        limits.enforce("max_unknown", 1)
    assert caught.value.code == "validation.invalid_input"
