"""Security: no secret value reaches output or errors; the baseline floor cannot be removed."""

from __future__ import annotations

import io
import json

import pytest
from accel_contracts import ContractError

from accel_config import Config, ConfigError, EnvSecretResolver, assemble, redact
from accel_config.cli import main
from conftest import Tree

SENTINEL = "SENTINEL-VALUE-DO-NOT-LEAK-4242"
SHAPE = "ghp_" + "Q" * 36  # a GitHub-token shape the redaction rules must catch
FLOOR = {"C03": "identity.authn", "C04": "authz.policy", "C09": "audit.sink",
         "E01": "telemetry.core", "E05": "governance.devsecops"}
SECRET_SCHEMA = {"properties": {"api_key": {"type": "string", "x-secret": True},
                                "endpoint": {"type": "string", "default": "https://x.test"},
                                "retries": {"type": "integer", "default": 3}}}


def _floor(tree: Tree, *, skip: str | None = None) -> list[str]:
    tree.module("C01", "contracts.core")
    ids = ["C01"]
    for module_id, capability in FLOOR.items():
        if module_id == skip:
            continue
        tree.module(module_id, capability, requires={"contracts.core": "^0.1.0"})
        ids.append(module_id)
    return ids


def _secret_module(tree: Tree) -> None:
    tree.module("K01", "knowledge.ingest", requires={"contracts.core": "^0.1.0"},
                schema=SECRET_SCHEMA)


def test_plaintext_credential_in_solution_is_refused_without_echo(tree: Tree) -> None:
    tree.module("C01", "contracts.core")
    path = tree.solution(["C01"], credentials={"llm": SHAPE})
    with pytest.raises(ConfigError) as caught:
        Config.resolve(path, tree.modules_dir, env={})
    assert caught.value.kinds() == ["plaintext_credential"]
    assert SHAPE not in str(caught.value)
    assert SHAPE not in repr(caught.value.problems)


def test_plaintext_secret_in_project_file_is_refused_without_echo(tree: Tree) -> None:
    _secret_module(tree)
    tree.module("C01", "contracts.core")
    solution = tree.solution(["C01", "K01"])
    project = tree.config_file({"K01": {"api_key": SENTINEL}})
    with pytest.raises(ConfigError) as caught:
        Config.resolve(solution, tree.modules_dir, config_file=project, env={})
    assert caught.value.kinds() == ["plaintext_credential"]
    assert SENTINEL not in str(caught.value)


def test_secret_reference_in_project_file_is_accepted_and_redacted(tree: Tree) -> None:
    _secret_module(tree)
    tree.module("C01", "contracts.core")
    solution = tree.solution(["C01", "K01"])
    project = tree.config_file({"K01": {"api_key": "secret://demo/k01"}})
    snapshot = Config.resolve(solution, tree.modules_dir, config_file=project, env={})
    assert snapshot.get("K01.api_key") == "secret://demo/k01"
    assert "secret://demo/k01" not in json.dumps(snapshot.to_safe_dict())
    assert "secret://***" in json.dumps(snapshot.to_safe_dict())


def test_environment_secret_value_never_appears_in_errors(tree: Tree) -> None:
    _secret_module(tree)
    tree.module("C01", "contracts.core")
    solution = tree.solution(["C01", "K01"])
    env = {"ACCEL__K01__RETRIES": SENTINEL, "ACCEL__K01__ENDPOINT": "https://x.test"}
    with pytest.raises(ConfigError) as caught:
        Config.resolve(solution, tree.modules_dir, env=env)
    assert caught.value.kinds() == ["env_type_error"]
    assert SENTINEL not in str(caught.value)


def test_snapshot_repr_and_safe_dict_hide_sensitive_values(tree: Tree) -> None:
    _secret_module(tree)
    tree.module("C01", "contracts.core")
    solution = tree.solution(["C01", "K01"], credentials={"llm": "secret://demo/llm"})
    env = {"ACCEL__K01__API_KEY": "secret://demo/k01"}
    snapshot = Config.resolve(solution, tree.modules_dir, env=env)
    rendered = repr(snapshot) + str(snapshot) + json.dumps(snapshot.to_safe_dict())
    assert "secret://demo/k01" not in rendered
    assert "secret://demo/llm" not in rendered
    assert "secret://***" in rendered


def test_redaction_catches_secret_shapes_in_any_key() -> None:
    data = {"note": SHAPE, "plain": "ordinary text", "count": 4}
    safe = redact(data)
    assert SHAPE not in json.dumps(safe)
    assert safe["plain"] == "ordinary text" and safe["count"] == 4


def test_cli_config_show_json_holds_no_secret_value(tree: Tree) -> None:
    _secret_module(tree)
    tree.module("C01", "contracts.core")
    path = tree.solution(["C01", "K01"], credentials={"llm": "secret://demo/llm"})
    out = io.StringIO()
    env = {"ACCEL__K01__API_KEY": "secret://demo/k01"}
    code = main(["config", "show", str(path), "-m", str(tree.modules_dir), "--json"],
                env=env, stdout=out)
    assert code == 0
    assert "secret://demo/k01" not in out.getvalue()
    assert "secret://demo/llm" not in out.getvalue()


def test_cli_error_output_holds_no_secret_value(tree: Tree) -> None:
    _secret_module(tree)
    tree.module("C01", "contracts.core")
    path = tree.solution(["C01", "K01"])
    out = io.StringIO()
    code = main(["config", "validate", str(path), "-m", str(tree.modules_dir)],
                 env={"ACCEL__K01__RETRIES": SENTINEL}, stdout=out)
    assert code == 1
    assert SENTINEL not in out.getvalue()


def test_production_refuses_the_development_secret_resolver() -> None:
    with pytest.raises(ContractError) as caught:
        EnvSecretResolver("production", env={})
    assert caught.value.code == "policy.blocked"


def test_development_resolver_reads_and_does_not_echo_on_failure() -> None:
    resolver = EnvSecretResolver("development", env={"ACCEL_SECRET_DEMO_LLM": SENTINEL})
    assert resolver.resolve("secret://demo/llm") == SENTINEL
    assert SENTINEL not in repr(resolver)
    with pytest.raises(ContractError) as caught:
        resolver.resolve("secret://demo/missing")
    assert "ACCEL_SECRET_DEMO_MISSING" in str(caught.value)
    assert SENTINEL not in str(caught.value)


def test_development_resolver_rejects_a_non_reference() -> None:
    with pytest.raises(ContractError):
        EnvSecretResolver("development", env={}).resolve("not-a-reference")


# ---- the baseline floor cannot be removed by configuration

@pytest.mark.parametrize("env", [
    {"ACCEL__C02__BASELINE_CAPABILITIES": "[]"},
    {"ACCEL__C02__BASELINE_CAPABILITIES": ""},
    {"ACCEL__C02__BASELINE_CAPABILITIES": "identity.authn"},
])
def test_environment_cannot_remove_the_floor(tree: Tree, env: dict[str, str]) -> None:
    ids = _floor(tree, skip="E05")
    solution = tree.solution(ids)
    with pytest.raises(ConfigError) as caught:
        assemble(solution, tree.modules_dir, env=env)
    assert "governance.devsecops" in str(caught.value)


def test_empty_project_file_list_cannot_remove_the_floor(tree: Tree) -> None:
    ids = _floor(tree, skip="E05")
    solution = tree.solution(ids)
    project = tree.config_file({"C02": {"baseline_capabilities": []}})
    with pytest.raises(ConfigError) as caught:
        assemble(solution, tree.modules_dir, config_file=project, env={})
    assert "governance.devsecops" in str(caught.value)


def test_project_file_and_environment_together_cannot_remove_the_floor(tree: Tree) -> None:
    ids = _floor(tree, skip="C03")
    solution = tree.solution(ids)
    project = tree.config_file({"C02": {"baseline_capabilities": []}})
    with pytest.raises(ConfigError) as caught:
        assemble(solution, tree.modules_dir, config_file=project,
                 env={"ACCEL__C02__BASELINE_CAPABILITIES": "[]"})
    assert "identity.authn" in str(caught.value)


def test_complete_solution_still_assembles_with_empty_configuration(tree: Tree) -> None:
    ids = _floor(tree)
    solution = tree.solution(ids)
    project = tree.config_file({"C02": {"baseline_capabilities": []}})
    assembly = assemble(solution, tree.modules_dir, config_file=project,
                        env={"ACCEL__C02__BASELINE_CAPABILITIES": "[]"})
    assert "governance.devsecops" in assembly.capabilities()

