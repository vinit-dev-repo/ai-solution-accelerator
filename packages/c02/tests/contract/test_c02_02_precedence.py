"""C02-02: configuration precedence defaults < project file < environment (fixtures c02-02)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml
from accel_contracts import validate

from accel_config import Config, load_solution
from conftest import FIXTURES, Tree, load_json

pytestmark = pytest.mark.task("C02-02")

TASK_DIR = FIXTURES / "c02-02"
CASE = load_json(TASK_DIR / "cases" / "precedence.json")


def test_valid_fixture_matches_schema() -> None:
    document = load_json(TASK_DIR / "valid" / "solution-manifest.with-policies.json")
    assert validate("solution-manifest", document["data"]) == []


def test_precedence_case(tree: Tree, monkeypatch: pytest.MonkeyPatch) -> None:
    tree.module("C01", "contracts.core")
    tree.module("K01", "knowledge.ingest", requires={"contracts.core": "^0.1.0"},
                schema=CASE["schema"])
    policies = CASE["policies"]
    solution = tree.solution(["C01", "K01"], policies=policies)
    project = tree.config_file({"K01": CASE["file"]})
    environment = dict(CASE["environment"])
    snapshot = Config.resolve(solution, tree.modules_dir, config_file=project, env=environment)

    for key, expected in CASE["expected"].items():
        assert snapshot.get(key) is not None, key
        actual = snapshot.get(key)
        if isinstance(actual, tuple):
            actual = list(actual)
        assert actual == expected["value"], key
        origin = snapshot.provenance(key)
        assert origin is not None and origin.layer == expected["layer"], key


def test_environment_variables_are_read_from_the_mapping_not_the_process(tree: Tree) -> None:
    """The env mapping passed in is authoritative: nothing leaks from os.environ."""
    tree.module("K01", "knowledge.ingest", schema={"properties": {"x": {"type": "integer",
                                                                     "default": 1}}})
    tree.module("C01", "contracts.core")
    solution = tree.solution(["C01", "K01"])
    snapshot = Config.resolve(solution, tree.modules_dir, env={})
    assert snapshot.get("K01.x") == 1


def test_file_layer_of_policies_is_the_solution_manifest(tree: Tree) -> None:
    tree.module("C01", "contracts.core")
    path = tree.solution(["C01"], policies={"max_agent_steps": 7})
    solution = load_solution(path)
    assert solution.policies["max_agent_steps"] == 7
    snapshot = Config.resolve(path, tree.modules_dir, env={})
    assert snapshot.provenance("policies.max_agent_steps").layer == "file"
    assert yaml.safe_load(path.read_text(encoding="utf-8"))["policies"] == {"max_agent_steps": 7}


def test_json_project_file_is_accepted(tree: Tree, tmp_path: Path) -> None:
    tree.module("C01", "contracts.core")
    tree.module("K01", "knowledge.ingest", schema={"properties": {"x": {"type": "integer",
                                                                     "default": 1}}})
    solution = tree.solution(["C01", "K01"])
    project = tmp_path / "config.json"
    project.write_text(json.dumps({"K01": {"x": 9}}), encoding="utf-8")
    snapshot = Config.resolve(solution, tree.modules_dir, config_file=project, env={})
    assert snapshot.get("K01.x") == 9
