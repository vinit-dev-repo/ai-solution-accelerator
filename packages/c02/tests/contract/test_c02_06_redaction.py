"""C02-06: secret references and redaction (fixtures c02-06)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from accel_contracts import validate

from accel_config import ConfigError, find_plaintext_secrets, load_solution, redact
from conftest import FIXTURES, load_json

pytestmark = pytest.mark.task("C02-06")

TASK_DIR = FIXTURES / "c02-06"
CASE = load_json(TASK_DIR / "cases" / "redaction.json")


def test_valid_fixture_matches_schema() -> None:
    fixture = load_json(TASK_DIR / "valid" / "solution-manifest.secret-references.json")
    assert validate("solution-manifest", fixture["data"]) == []


def test_invalid_fixture_is_rejected(tmp_path: Path) -> None:
    fixture = load_json(TASK_DIR / "invalid" / "solution-manifest.credential-not-a-string.json")
    assert validate("solution-manifest", fixture["data"])
    target = tmp_path / "solution.json"
    target.write_text(json.dumps(fixture["data"]), encoding="utf-8")
    with pytest.raises(ConfigError) as caught:
        load_solution(target)
    assert caught.value.kinds() == ["plaintext_credential"]


def test_redaction_matches_expected() -> None:
    assert redact(CASE["input"], CASE["schema"]) == CASE["expected"]


def test_plaintext_paths_match_expected() -> None:
    found = find_plaintext_secrets(CASE["input"], CASE["schema"])
    assert sorted((list(p) for p in found), key=str) == sorted(CASE["plaintext_paths"], key=str)


def test_redacted_output_holds_no_fixture_secret_value() -> None:
    """Every plaintext value in the input is absent from the redacted output."""
    rendered = repr(redact(CASE["input"], CASE["schema"]))
    for path in CASE["plaintext_paths"]:
        node = CASE["input"]
        for part in path:
            node = node[part]
        assert str(node) not in rendered, path
