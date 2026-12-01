"""The baseline rule: the code floor, its conditional rule, and assembly failures."""

from __future__ import annotations

import dataclasses

import pytest

from accel_config import (
    FLOOR,
    BaselineRule,
    Config,
    ConfigError,
    assemble,
    baseline_requirements,
    create_lock,
    unconditional_floor,
)
from conftest import Tree

ENV_NO_OVERRIDES: dict[str, str] = {}

# The table in baseline.py and in the manual, pinned here on purpose.
TABLE = {
    "contracts.core": ("C01", None),
    "identity.authn": ("C03", None),
    "authz.policy": ("C04", None),
    "audit.sink": ("C09", None),
    "telemetry.core": ("E01", None),
    "governance.devsecops": ("E05", None),
    "ai.guardrails": ("A07", "llm.gateway"),
}


def _floor_modules(tree: Tree, *, skip: frozenset[str] = frozenset()) -> list[str]:
    """Add the six unconditional baseline modules (except ``skip``) to a tree."""
    specs = [("C01", "contracts.core", None), ("C03", "identity.authn", "contracts.core"),
             ("C04", "authz.policy", "contracts.core"), ("C09", "audit.sink", "contracts.core"),
             ("E01", "telemetry.core", "contracts.core"),
             ("E05", "governance.devsecops", "contracts.core")]
    ids = []
    for module_id, capability, needs in specs:
        if module_id in skip:
            continue
        requires = {needs: "^0.1.0"} if needs else {}
        tree.module(module_id, capability, requires=requires)
        ids.append(module_id)
    return ids


def test_floor_is_the_manual_table() -> None:
    assert {rule.capability: (rule.module, rule.when) for rule in FLOOR} == TABLE
    assert unconditional_floor() == (
        "contracts.core", "identity.authn", "authz.policy", "audit.sink",
        "telemetry.core", "governance.devsecops")


def test_floor_cannot_be_changed_at_run_time() -> None:
    assert isinstance(FLOOR, tuple)
    with pytest.raises(dataclasses.FrozenInstanceError):
        FLOOR[0].capability = "nothing.required"  # type: ignore[misc]
    assert BaselineRule("x.y", "X01") == BaselineRule("x.y", "X01")


def test_requirements_conditional_rule_needs_an_enabled_provider() -> None:
    providers = {"contracts.core": "C01", "llm.gateway": "A01"}
    on = baseline_requirements(providers, {"C01": True, "A01": True})
    off = baseline_requirements(providers, {"C01": True, "A01": False})
    assert "ai.guardrails" in [r.capability for r in on]
    assert "ai.guardrails" not in [r.capability for r in off]
    reason = next(r.reason for r in on if r.capability == "ai.guardrails")
    assert reason == "required because llm.gateway is present (provided by A01)"


def test_requirements_configuration_only_adds() -> None:
    required = baseline_requirements({}, {}, ["search.index", "contracts.core"])
    names = [r.capability for r in required]
    assert names[:6] == list(unconditional_floor())
    assert "search.index" in names
    assert names.count("contracts.core") == 1
    added = next(r for r in required if r.capability == "search.index")
    assert added.reason == "added by configuration (C02.baseline_capabilities)"


def test_all_baseline_providers_assemble(tree: Tree) -> None:
    _floor_modules(tree)
    solution = tree.solution(["C01", "C03", "C04", "C09", "E01", "E05"])
    assembly = assemble(solution, tree.modules_dir, env=ENV_NO_OVERRIDES)
    assert set(unconditional_floor()) <= set(assembly.capabilities())
    assert assembly.health()["status"] == "ok"


@pytest.mark.parametrize("missing", ["C03", "C04", "C09", "E01", "E05"])
def test_removing_any_unconditional_provider_fails_naming_it(tree: Tree, missing: str) -> None:
    _floor_modules(tree, skip=frozenset({missing}))
    solution = tree.solution([m for m in ("C01", "C03", "C04", "C09", "E01", "E05")
                              if m != missing])
    with pytest.raises(ConfigError) as caught:
        assemble(solution, tree.modules_dir, env=ENV_NO_OVERRIDES)
    assert caught.value.kinds() == ["baseline_missing"]
    capability = next(cap for cap, (module, _) in TABLE.items() if module == missing)
    assert any(capability in str(p) and p.kind == "baseline_missing"
               for p in caught.value.problems)


def test_removing_devsecops_names_the_capability(tree: Tree) -> None:
    _floor_modules(tree, skip=frozenset({"E05"}))
    solution = tree.solution(["C01", "C03", "C04", "C09", "E01"])
    with pytest.raises(ConfigError) as caught:
        assemble(solution, tree.modules_dir, env=ENV_NO_OVERRIDES)
    [problem] = caught.value.problems
    assert problem.kind == "baseline_missing"
    assert "governance.devsecops" in problem.message


def test_disabled_baseline_provider_is_a_failure(tree: Tree) -> None:
    _floor_modules(tree)
    solution = tree.solution(["C01", "C03", "C04", "C09", "E01", "E05"],
                             policies={"modules": {"E01": {"enabled": False}}})
    with pytest.raises(ConfigError) as caught:
        assemble(solution, tree.modules_dir, env=ENV_NO_OVERRIDES)
    assert caught.value.kinds() == ["baseline_missing"]
    assert "telemetry.core" in str(caught.value) and "disabled" in str(caught.value)


def test_gateway_without_guardrails_fails_with_reason(tree: Tree) -> None:
    _floor_modules(tree)
    tree.module("A01", "llm.gateway", requires={"contracts.core": "^0.1.0"})
    solution = tree.solution(["C01", "C03", "C04", "C09", "E01", "E05", "A01"])
    with pytest.raises(ConfigError) as caught:
        assemble(solution, tree.modules_dir, env=ENV_NO_OVERRIDES)
    assert caught.value.kinds() == ["baseline_missing"]
    message = caught.value.problems[0].message
    assert "ai.guardrails" in message
    assert "required because llm.gateway is present" in message


def test_gateway_with_guardrails_passes(tree: Tree) -> None:
    _floor_modules(tree)
    tree.module("A01", "llm.gateway", requires={"contracts.core": "^0.1.0"})
    tree.module("A07", "ai.guardrails", requires={"contracts.core": "^0.1.0"})
    solution = tree.solution(["C01", "C03", "C04", "C09", "E01", "E05", "A01", "A07"])
    assembly = assemble(solution, tree.modules_dir, env=ENV_NO_OVERRIDES)
    assert "ai.guardrails" in assembly.capabilities()


def test_no_gateway_means_no_guardrails_needed(tree: Tree) -> None:
    _floor_modules(tree)
    solution = tree.solution(["C01", "C03", "C04", "C09", "E01", "E05"])
    plan = assemble(solution, tree.modules_dir, env=ENV_NO_OVERRIDES).plan
    assert "ai.guardrails" not in [r.capability for r in plan.baseline]


def test_disabled_gateway_means_no_guardrails_needed(tree: Tree) -> None:
    _floor_modules(tree)
    tree.module("A01", "llm.gateway", requires={"contracts.core": "^0.1.0"})
    solution = tree.solution(["C01", "C03", "C04", "C09", "E01", "E05", "A01"],
                             policies={"modules": {"A01": {"enabled": False}}})
    plan = assemble(solution, tree.modules_dir, env=ENV_NO_OVERRIDES).plan
    assert "ai.guardrails" not in [r.capability for r in plan.baseline]


def test_disabled_guardrails_with_gateway_fails(tree: Tree) -> None:
    _floor_modules(tree)
    tree.module("A01", "llm.gateway", requires={"contracts.core": "^0.1.0"})
    tree.module("A07", "ai.guardrails", requires={"contracts.core": "^0.1.0"})
    solution = tree.solution(["C01", "C03", "C04", "C09", "E01", "E05", "A01", "A07"],
                             policies={"modules": {"A07": {"enabled": False}}})
    with pytest.raises(ConfigError) as caught:
        assemble(solution, tree.modules_dir, env=ENV_NO_OVERRIDES)
    assert "ai.guardrails" in str(caught.value) and "disabled" in str(caught.value)


def test_config_added_capability_is_enforced(tree: Tree) -> None:
    _floor_modules(tree)
    solution = tree.solution(["C01", "C03", "C04", "C09", "E01", "E05"])
    config_file = tree.config_file({"C02": {"baseline_capabilities": ["search.index"]}})
    with pytest.raises(ConfigError) as caught:
        assemble(solution, tree.modules_dir, config_file=config_file, env=ENV_NO_OVERRIDES)
    assert "search.index" in str(caught.value)
    assert "added by configuration" in str(caught.value)


def test_lock_create_does_not_enforce_the_baseline(tree: Tree) -> None:
    """Assembly is the single enforcement point: a lock of an incomplete solution is written."""
    _floor_modules(tree, skip=frozenset({"E05"}))
    solution = tree.solution(["C01", "C03", "C04", "C09", "E01"])
    assert len(create_lock(solution, tree.modules_dir).modules) == 5


def test_config_validate_does_not_enforce_the_baseline(tree: Tree) -> None:
    _floor_modules(tree, skip=frozenset({"E05"}))
    solution = tree.solution(["C01", "C03", "C04", "C09", "E01"])
    snapshot = Config.resolve(solution, tree.modules_dir, env=ENV_NO_OVERRIDES)
    assert snapshot.baseline_capabilities == ()
