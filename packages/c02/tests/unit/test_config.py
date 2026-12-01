"""Configuration loading: precedence (defaults < project file < environment), typing, provenance."""

from __future__ import annotations

import json

import pytest

from accel_config import Config, ConfigError, read_environment, variable_name
from conftest import Tree

SCHEMA = {
    "required": ["endpoint"],
    "properties": {
        "endpoint": {"type": "string"},
        "batch": {"type": "integer", "minimum": 1, "maximum": 500, "default": 50},
        "verbose": {"type": "boolean", "default": False},
        "mode": {"enum": ["fast", "exact"], "default": "fast"},
        "tags": {"type": "array", "items": {"type": "string"}, "default": []},
        "retry": {"type": "object", "properties": {"max-delay": {"type": "integer",
                                                                "default": 30}}},
    },
}


def _k01(tree: Tree, *, file: dict | None = None, env: dict | None = None):
    tree.module("C01", "contracts.core")
    tree.module("K01", "knowledge.ingest", requires={"contracts.core": "^0.1.0"}, schema=SCHEMA)
    solution = tree.solution(["C01", "K01"])
    project = tree.config_file({"K01": file}) if file is not None else None
    return Config.resolve(solution, tree.modules_dir, config_file=project, env=env or {})


def test_defaults_apply_when_nothing_else_is_set(tree: Tree) -> None:
    snapshot = _k01(tree, file={"endpoint": "https://a.test"})
    assert snapshot.get("K01.batch") == 50
    assert snapshot.provenance("K01.batch").layer == "default"
    assert snapshot.get("K01.retry.max-delay") == 30


def test_file_overrides_default(tree: Tree) -> None:
    snapshot = _k01(tree, file={"endpoint": "https://a.test", "batch": 7})
    assert snapshot.get("K01.batch") == 7
    origin = snapshot.provenance("K01.batch")
    assert origin.layer == "file" and origin.source.endswith("config.yaml")


def test_environment_overrides_file_and_default(tree: Tree) -> None:
    snapshot = _k01(tree, file={"endpoint": "https://a.test", "batch": 7},
                    env={"ACCEL__K01__BATCH": "9", "ACCEL__K01__ENDPOINT": "https://b.test"})
    assert snapshot.get("K01.batch") == 9
    assert snapshot.get("K01.endpoint") == "https://b.test"
    origin = snapshot.provenance("K01.batch")
    assert origin.layer == "environment" and origin.source == "ACCEL__K01__BATCH"


def test_environment_list_as_json_and_as_comma_list(tree: Tree) -> None:
    as_json = _k01(tree, file={"endpoint": "x"}, env={"ACCEL__K01__TAGS": '["a", "b"]'})
    assert list(as_json.get("K01.tags")) == ["a", "b"]
    as_comma = _k01(tree, file={"endpoint": "x"}, env={"ACCEL__K01__TAGS": "a, b,c"})
    assert list(as_comma.get("K01.tags")) == ["a", "b", "c"]


def test_environment_value_is_typed_by_schema(tree: Tree) -> None:
    snapshot = _k01(tree, file={"endpoint": "x"},
                    env={"ACCEL__K01__VERBOSE": "On", "ACCEL__K01__RETRY__MAX_DELAY": "5"})
    assert snapshot.get("K01.verbose") is True
    assert snapshot.get("K01.retry.max-delay") == 5


def test_environment_type_error_is_reported_without_the_value(tree: Tree) -> None:
    with pytest.raises(ConfigError) as caught:
        _k01(tree, file={"endpoint": "x"}, env={"ACCEL__K01__BATCH": "not-a-number"})
    kinds = caught.value.kinds()
    assert "env_type_error" in kinds
    assert "not-a-number" not in str(caught.value)


def test_unknown_environment_variable_is_reported(tree: Tree) -> None:
    with pytest.raises(ConfigError) as caught:
        _k01(tree, file={"endpoint": "x"}, env={"ACCEL__K01__BATCHSIZE": "5"})
    assert caught.value.kinds() == ["env_unknown_variable"]


def test_range_violation_in_file_names_the_key(tree: Tree) -> None:
    with pytest.raises(ConfigError) as caught:
        _k01(tree, file={"endpoint": "x", "batch": 9999})
    [problem] = caught.value.problems
    assert problem.kind == "config_invalid"
    assert problem.key == "K01.batch"


def test_missing_required_setting_hints_at_the_variable(tree: Tree) -> None:
    with pytest.raises(ConfigError) as caught:
        _k01(tree, file={"batch": 3})
    [problem] = caught.value.problems
    assert problem.kind == "config_missing"
    assert "ACCEL__K01__ENDPOINT" in problem.message


def test_policies_cannot_be_set_in_the_project_file(tree: Tree) -> None:
    tree.module("C01", "contracts.core")
    solution = tree.solution(["C01"])
    project = tree.config_file({"policies": {"max_attempts": 5}})
    with pytest.raises(ConfigError) as caught:
        Config.resolve(solution, tree.modules_dir, config_file=project, env={})
    assert "solution manifest" in str(caught.value)


def test_unknown_section_in_project_file_is_reported(tree: Tree) -> None:
    tree.module("C01", "contracts.core")
    solution = tree.solution(["C01"])
    project = tree.config_file({"K99": {"x": 1}})
    with pytest.raises(ConfigError) as caught:
        Config.resolve(solution, tree.modules_dir, config_file=project, env={})
    assert caught.value.kinds() == ["section_unknown"]


def test_unknown_section_lookup_raises(tree: Tree) -> None:
    snapshot = _k01(tree, file={"endpoint": "x"})
    with pytest.raises(ConfigError) as caught:
        snapshot.section("NOPE")
    assert caught.value.kinds() == ["section_unknown"]


def test_json_project_file_and_yaml_project_file_agree(tree: Tree, tmp_path) -> None:
    tree.module("C01", "contracts.core")
    tree.module("K01", "knowledge.ingest", requires={"contracts.core": "^0.1.0"}, schema=SCHEMA)
    solution = tree.solution(["C01", "K01"])
    as_json = tmp_path / "config.json"
    as_json.write_text(json.dumps({"K01": {"endpoint": "x", "batch": 4}}), encoding="utf-8")
    from_json = Config.resolve(solution, tree.modules_dir, config_file=as_json, env={})
    as_yaml = tree.config_file({"K01": {"endpoint": "x", "batch": 4}})
    from_yaml = Config.resolve(solution, tree.modules_dir, config_file=as_yaml, env={})
    assert from_json.to_dict() == from_yaml.to_dict()


def test_read_environment_ignores_other_variables() -> None:
    schemas = {"K01": SCHEMA}
    overrides, problems = read_environment({"PATH": "/bin", "HOME": "/h"}, schemas, {})
    assert overrides == [] and problems == []


def test_variable_name_is_the_inverse_of_the_parser() -> None:
    assert variable_name("K01", ["retry", "max-delay"]) == "ACCEL__K01__RETRY__MAX_DELAY"
    overrides, problems = read_environment(
        {variable_name("K01", ["retry", "max-delay"]): "7"}, {"K01": SCHEMA}, {})
    assert problems == [] and overrides[0].path == ("retry", "max-delay")
