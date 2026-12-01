"""C02-05: scaffold generator (fixtures c02-05).

The scaffold tree of each fixture case is checked by file list and by what the
solution assembles to. The generated module is also run against its own
conformance kit and tests, in a subprocess, so the skeleton is known to work.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest
from accel_contracts import validate

from accel_config import Config, assemble, scaffold_module, scaffold_solution
from conftest import FIXTURES, load_json

pytestmark = pytest.mark.task("C02-05")

TASK_DIR = FIXTURES / "c02-05"
TREES = load_json(TASK_DIR / "cases" / "scaffold-trees.json")


def test_valid_fixture_matches_schema() -> None:
    fixture = load_json(TASK_DIR / "valid" / "result.scaffold-mock-echo.json")
    assert validate("result", fixture["data"]) == []


def test_invalid_fixture_is_rejected() -> None:
    fixture = load_json(TASK_DIR / "invalid" / "result.failed-without-error.json")
    assert validate("result", fixture["data"])


def test_module_scaffold_files_match_fixture(tmp_path: Path) -> None:
    written = scaffold_module("K07", tmp_path / "k07")
    assert written == TREES["module"]["files"]
    assert all((tmp_path / "k07" / name).is_file() for name in written)


def test_solution_scaffold_files_match_fixture(tmp_path: Path) -> None:
    written = scaffold_solution("demo", tmp_path / "demo")
    sample = TREES["solution"]["sample_module_dir"] + "/"
    outside = [name for name in written if not name.startswith(sample)]
    assert outside == TREES["solution"]["files_outside_sample_module"]
    assert all(name.startswith(sample) for name in written if name not in outside)


def test_scaffolded_solution_assembles_as_written(tmp_path: Path) -> None:
    target = tmp_path / "demo"
    scaffold_solution("demo", target)
    snapshot_plan = assemble(target / "solution.yaml", target / "modules",
                             config_file=target / "config.yaml", env={}).plan
    assert [m.module_id for m in snapshot_plan.modules] == TREES["solution"]["build_order"]
    assert [r.capability for r in snapshot_plan.baseline] == TREES["solution"]["baseline"]
    snapshot = Config.resolve(target / "solution.yaml", target / "modules",
                              config_file=target / "config.yaml", env={})
    assert snapshot.get("S01.greeting") == "hello from demo"


def test_scaffolded_module_passes_its_own_conformance_and_tests(tmp_path: Path) -> None:
    target = tmp_path / "k07"
    scaffold_module("K07", target)
    completed = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider"],
        cwd=target, capture_output=True, text=True, timeout=240, check=False)
    assert completed.returncode == 0, completed.stdout + completed.stderr
