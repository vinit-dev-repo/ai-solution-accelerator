"""Assembly: plan before instantiate, provider and capability selection, factories, health."""

from __future__ import annotations

from typing import Any

import pytest
from accel_contracts import ContractError

from accel_config import (
    ConfigError,
    ModuleRegistry,
    assemble,
    load_entrypoint,
    plan_assembly,
)
from conftest import MOCK_FACTORY, Tree

FLOOR_CAPABILITIES = {
    "C03": "identity.authn",
    "C04": "authz.policy",
    "C09": "audit.sink",
    "E01": "telemetry.core",
    "E05": "governance.devsecops",
}


def add_floor(tree: Tree) -> list[str]:
    """C01 plus the baseline floor (mock providers). Returns the ids to list in a solution."""
    tree.module("C01", "contracts.core")
    for module_id, capability in FLOOR_CAPABILITIES.items():
        tree.module(module_id, capability, requires={"contracts.core": "^0.1.0"})
    return ["C01", *FLOOR_CAPABILITIES]


def add_k01(tree: Tree, *, mock_flags: dict | None = None) -> None:
    tree.module("K01", "knowledge.ingest", requires={"contracts.core": "^0.1.0"},
                providers={"mock": {"entrypoint": MOCK_FACTORY,
                                    "capabilities": mock_flags or {"ingest": True}}})


class Recorder:
    """Builds factories that record each call. Wired only through the registry in a test."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, dict[str, Any], dict[str, Any]]] = []

    def factory(self, module_id: str):
        def build(config, ports):
            self.calls.append((module_id, dict(config), dict(ports)))
            return {"module": module_id}
        return build


def _registry(recorder: Recorder, *ids: str) -> ModuleRegistry:
    registry = ModuleRegistry()
    for module_id in ids:
        registry.register(module_id, recorder.factory(module_id))
        registry.register(module_id, recorder.factory(module_id + "-mock"), provider="mock")
    return registry


def test_provider_flag_failure_instantiates_nothing(tree: Tree) -> None:
    floor = add_floor(tree)
    add_k01(tree, mock_flags={"ingest": False})
    solution = tree.solution([*floor, {"id": "K01", "version": "0.1.0", "provider": "mock",
                                       "capabilities": ["ingest"]}])
    recorder = Recorder()
    with pytest.raises(ConfigError) as caught:
        assemble(solution, tree.modules_dir, registry=_registry(recorder, "C01", "K01"),
                 env={})
    assert caught.value.code == "capability.unsupported"
    assert caught.value.kinds() == ["capability_unsupported"]
    assert recorder.calls == [], "no module may be instantiated when the plan fails"


def test_unknown_provider_fails_before_instantiation(tree: Tree) -> None:
    floor = add_floor(tree)
    add_k01(tree)
    solution = tree.solution([*floor, {"id": "K01", "version": "0.1.0", "provider": "azure"}])
    recorder = Recorder()
    with pytest.raises(ConfigError) as caught:
        assemble(solution, tree.modules_dir, registry=_registry(recorder, "C01", "K01"),
                 env={})
    assert caught.value.kinds() == ["provider_unknown"]
    assert recorder.calls == []


def test_several_problems_are_reported_together(tree: Tree) -> None:
    floor = add_floor(tree)
    add_k01(tree)
    solution = tree.solution([*floor, {"id": "K01", "version": "0.1.0", "provider": "azure"}],
                             policies={"modules": {"Z99": {"enabled": False}}})
    with pytest.raises(ConfigError) as caught:
        plan_assembly(solution, tree.modules_dir, env={})
    assert caught.value.kinds() == ["module_unknown", "provider_unknown"]


def test_factories_receive_their_section_and_only_their_ports(tree: Tree) -> None:
    floor = add_floor(tree)
    add_k01(tree)
    solution = tree.solution([*floor, "K01"])
    recorder = Recorder()
    assembly = assemble(solution, tree.modules_dir, registry=_registry(recorder, "C01", "K01"),
                        env={})
    by_id = {call[0]: call for call in recorder.calls}
    assert set(by_id["K01"][2]) == {"contracts.core"}
    assert by_id["K01"][2]["contracts.core"] == {"module": "C01"}
    assert assembly.module("K01") == {"module": "K01"}
    assert assembly.order.index("C01") < assembly.order.index("K01")


def test_get_returns_the_provider_instance_and_explains_misses(tree: Tree) -> None:
    floor = add_floor(tree)
    add_k01(tree)
    solution = tree.solution([*floor, "K01"], policies={"modules": {"K01": {"enabled": False}}})
    recorder = Recorder()
    assembly = assemble(solution, tree.modules_dir, registry=_registry(recorder, "C01", "K01"),
                        env={})
    assert assembly.get("contracts.core") == {"module": "C01"}
    with pytest.raises(ConfigError) as disabled:
        assembly.get("knowledge.ingest")
    assert disabled.value.code == "capability.unsupported"
    assert disabled.value.kinds() == ["module_disabled"]
    with pytest.raises(ConfigError) as unknown:
        assembly.get("nope.nothing")
    assert unknown.value.kinds() == ["capability_unsupported"]
    assert "contracts.core" in str(unknown.value)


def test_disabled_module_is_not_instantiated(tree: Tree) -> None:
    floor = add_floor(tree)
    add_k01(tree)
    solution = tree.solution([*floor, "K01"], policies={"modules": {"K01": {"enabled": False}}})
    recorder = Recorder()
    assemble(solution, tree.modules_dir, registry=_registry(recorder, "C01", "K01"), env={})
    assert [call[0] for call in recorder.calls] == ["C01"]


def test_dependency_on_disabled_module_is_a_plan_failure(tree: Tree) -> None:
    floor = add_floor(tree)
    add_k01(tree)
    tree.module("K02", "knowledge.search", requires={"knowledge.ingest": "^0.1.0"})
    solution = tree.solution([*floor, "K01", "K02"],
                             policies={"modules": {"K01": {"enabled": False}}})
    with pytest.raises(ConfigError) as caught:
        plan_assembly(solution, tree.modules_dir, env={})
    assert "module_disabled" in caught.value.kinds()


def test_manifest_entrypoint_failure_is_reported_at_plan_time(tree: Tree) -> None:
    floor = add_floor(tree)
    tree.module("K01", "knowledge.ingest", entrypoint="no_such_package_xyz:create")
    solution = tree.solution([*floor, "K01"])
    with pytest.raises(ConfigError) as caught:
        plan_assembly(solution, tree.modules_dir, env={}, add_import_paths=False)
    assert caught.value.kinds() == ["entrypoint_invalid"]


def test_registered_factory_takes_precedence_over_entrypoint(tree: Tree) -> None:
    floor = add_floor(tree)
    tree.module("K01", "knowledge.ingest", entrypoint="no_such_package_xyz:create")
    solution = tree.solution([*floor, "K01"])
    registry = ModuleRegistry()
    registry.register("K01", lambda config, ports: "built")
    assembly = assemble(solution, tree.modules_dir, registry=registry, env={})
    assert assembly.get("knowledge.ingest") == "built"


def test_factory_failure_is_internal_error_without_the_original_text(tree: Tree) -> None:
    floor = add_floor(tree)
    solution = tree.solution(floor)
    registry = ModuleRegistry()

    def broken(config, ports):
        raise RuntimeError("password=hunter2-should-not-leak")

    registry.register("C01", broken)
    with pytest.raises(ContractError) as caught:
        assemble(solution, tree.modules_dir, registry=registry, env={})
    assert caught.value.code == "internal.error"
    assert "RuntimeError" in str(caught.value)
    assert "hunter2" not in str(caught.value)


def test_duplicate_registration_is_refused() -> None:
    registry = ModuleRegistry()
    registry.register("C01", lambda c, p: None)
    with pytest.raises(ConfigError) as caught:
        registry.register("C01", lambda c, p: None)
    assert caught.value.kinds() == ["duplicate_registration"]


def test_non_callable_registration_is_refused() -> None:
    with pytest.raises(ConfigError):
        ModuleRegistry().register("C01", "not callable")  # type: ignore[arg-type]


def test_load_entrypoint_rejects_malformed_and_missing_names() -> None:
    with pytest.raises(ValueError):
        load_entrypoint("accel_config.mocks")
    with pytest.raises(ValueError):
        load_entrypoint("accel_config.mocks:no_such_attribute")
    assert callable(load_entrypoint("accel_config.mocks:mock_module"))


def test_health_reports_degraded_when_a_module_fails(tree: Tree) -> None:
    floor = add_floor(tree)
    add_k01(tree)
    solution = tree.solution([*floor, "K01"])
    registry = ModuleRegistry()

    def bad_health(module):
        raise OSError("probe failed")

    registry.register("K01", lambda c, p: "k01", health=bad_health)
    assembly = assemble(solution, tree.modules_dir, registry=registry, env={})
    report = assembly.health()
    assert report["status"] == "degraded"
    assert report["modules"]["K01"] == {"status": "failed",
                                        "detail": "health entry raised OSError"}
    assert report["modules"]["C01"]["status"] == "ok"


@pytest.mark.parametrize("result, status", [
    ({"status": "ok"}, "ok"),
    ({"status": "down"}, "failed"),
    (False, "failed"),
    (None, "ok"),
])
def test_health_result_mapping(tree: Tree, result, status) -> None:
    floor = add_floor(tree)
    solution = tree.solution(floor)
    registry = ModuleRegistry()
    registry.register("C01", lambda c, p: "c01", health=lambda: result)
    assembly = assemble(solution, tree.modules_dir, registry=registry, env={})
    assert assembly.health()["modules"]["C01"]["status"] == status


def test_plan_to_dict_lists_build_order_capabilities_and_baseline(tree: Tree) -> None:
    floor = add_floor(tree)
    solution = tree.solution(floor)
    data = plan_assembly(solution, tree.modules_dir, env={}).to_dict()
    assert data["build_order"][0] == "C01"
    assert data["capabilities"]["contracts.core"] == "C01"
    assert data["capabilities"]["governance.devsecops"] == "E05"
    assert data["baseline"][0] == {"capability": "contracts.core",
                                   "reason": "baseline floor: C01 must provide it"}
    assert [entry["capability"] for entry in data["baseline"]] == [
        "contracts.core", "identity.authn", "authz.policy", "audit.sink",
        "telemetry.core", "governance.devsecops"]
