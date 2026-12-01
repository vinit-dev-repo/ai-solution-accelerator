"""Command line: exit codes (0 ok, 1 check failed, 2 usage or file error) and output shape."""

from __future__ import annotations

import io
import json
from pathlib import Path

import pytest

from accel_config import DependencyLock
from accel_config.cli import main
from conftest import Tree, copy_case

FLOOR = {"C03": "identity.authn", "C04": "authz.policy", "C09": "audit.sink",
         "E01": "telemetry.core", "E05": "governance.devsecops"}


def run(argv: list[str], env: dict[str, str] | None = None) -> tuple[int, str]:
    out = io.StringIO()
    code = main(argv, env={} if env is None else env, stdout=out)
    return code, out.getvalue()


@pytest.fixture
def solution(tree: Tree) -> Tree:
    """A complete, assemblable solution: C01, the five floor mocks and K01."""
    tree.module("C01", "contracts.core")
    for module_id, capability in FLOOR.items():
        tree.module(module_id, capability, requires={"contracts.core": "^0.1.0"})
    tree.module("K01", "knowledge.ingest", requires={"contracts.core": "^0.1.0"})
    tree.solution(["C01", *FLOOR, "K01"])
    return tree


def _solution_args(tree: Tree) -> list[str]:
    return [str(tree.root / "solution.yaml"), "-m", str(tree.modules_dir)]


def test_help_exits_zero() -> None:
    code, _ = run(["--help"])
    assert code == 0


def test_missing_arguments_is_a_usage_error() -> None:
    code, _ = run(["assemble"])
    assert code == 2


def test_config_validate_ok(solution: Tree) -> None:
    code, text = run(["config", "validate", *_solution_args(solution)])
    assert code == 0
    assert "Result: OK" in text


def test_config_show_redacts_and_lists_origins(solution: Tree) -> None:
    code, text = run(["config", "show", *_solution_args(solution)])
    assert code == 0
    assert "C02.baseline_capabilities" in text
    assert "[default:" in text


def test_missing_solution_file_is_a_file_error(tree: Tree) -> None:
    code, _ = run(["config", "validate", str(tree.root / "nope.yaml"), "-m",
                   str(tree.modules_dir)])
    assert code == 2


def test_invalid_solution_is_a_check_failure(tree: Tree) -> None:
    tree.module("C01", "contracts.core")
    path = tree.solution(["C01"])
    path.write_text(path.read_text(encoding="utf-8").replace("environment: development", ""),
                    encoding="utf-8")
    code, text = run(["config", "validate", str(path), "-m", str(tree.modules_dir)])
    assert code == 1
    assert "Result: FAILED" in text


def test_json_output_has_ok_and_problems(tree: Tree) -> None:
    tree.module("C01", "contracts.core")
    path = tree.solution(["C01"])
    path.write_text(path.read_text(encoding="utf-8").replace("environment: development", ""),
                    encoding="utf-8")
    code, text = run(["config", "validate", str(path), "-m", str(tree.modules_dir), "--json"])
    report = json.loads(text)
    assert code == 1
    assert report["ok"] is False
    assert report["problems"] and "kind" in report["problems"][0]


def test_lock_create_writes_a_loadable_lock(solution: Tree) -> None:
    target = solution.root / "accel.lock.json"
    code, _ = run(["lock", "create", *_solution_args(solution), "-o", str(target)])
    assert code == 0
    lock = DependencyLock.load(target)
    assert lock.build_order[0] == "C01"


def test_lock_create_to_stdout_is_json(solution: Tree) -> None:
    code, text = run(["lock", "create", *_solution_args(solution), "--json"])
    assert code == 0
    assert json.loads(text)["lock"]["lock_version"] == "0.1.0"


def test_lock_verify_passes_then_fails_on_drift(solution: Tree) -> None:
    lock_path = solution.root / "accel.lock.json"
    assert run(["lock", "create", *_solution_args(solution), "-o", str(lock_path)])[0] == 0
    assert run(["lock", "verify", str(lock_path), *_solution_args(solution)])[0] == 0
    manifest = solution.modules_dir / "k01.yaml"
    manifest.write_text(manifest.read_text(encoding="utf-8").replace(
        "license: Proprietary", "license: Changed"), encoding="utf-8")
    code, text = run(["lock", "verify", str(lock_path), *_solution_args(solution)])
    assert code == 1
    assert "resource.conflict" in text


def test_lock_verify_missing_file_is_a_file_error(solution: Tree) -> None:
    code, _ = run(["lock", "verify", str(solution.root / "missing.lock.json"),
                   *_solution_args(solution)])
    assert code == 2


def test_assemble_check_reports_baseline_and_instantiates_nothing(solution: Tree) -> None:
    code, text = run(["assemble", *_solution_args(solution), "--check"])
    assert code == 0
    assert "baseline: contracts.core" in text
    assert "nothing instantiated" in text


def test_assemble_instantiates_and_reports_health(solution: Tree) -> None:
    code, text = run(["assemble", *_solution_args(solution)])
    assert code == 0
    assert "health ok" in text
    assert "Result: OK" in text


def test_assemble_without_the_floor_is_a_check_failure(solution: Tree) -> None:
    (solution.modules_dir / "e05.yaml").unlink()
    (solution.root / "solution.yaml").write_text(
        (solution.root / "solution.yaml").read_text(encoding="utf-8").replace(
            "- id: E05\n  version: 0.1.0\n", ""), encoding="utf-8")
    code, text = run(["assemble", *_solution_args(solution), "--check", "--json"])
    report = json.loads(text)
    assert code == 1
    assert report["ok"] is False
    assert any(p["kind"] == "baseline_missing" and "governance.devsecops" in p["message"]
               for p in report["problems"])


def test_assemble_with_a_bad_provider_is_a_check_failure(solution: Tree) -> None:
    path = solution.root / "solution.yaml"
    path.write_text(path.read_text(encoding="utf-8").replace(
        "- id: K01\n  version: 0.1.0", "- id: K01\n  version: 0.1.0\n  provider: nope"),
        encoding="utf-8")
    code, text = run(["assemble", *_solution_args(solution), "--check"])
    assert code == 1
    assert "provider_unknown" in text


def test_scaffold_module_creates_files_and_exits_zero(tmp_path: Path) -> None:
    target = tmp_path / "k07"
    code, text = run(["scaffold", "module", "K07", str(target)])
    assert code == 0
    assert "Result: OK" in text
    assert (target / "module.yaml").is_file()


def test_scaffold_into_a_non_empty_directory_is_a_file_error(tmp_path: Path) -> None:
    target = tmp_path / "busy"
    target.mkdir()
    (target / "keep.txt").write_text("x", encoding="utf-8")
    code, _ = run(["scaffold", "module", "K07", str(target)])
    assert code == 2


def test_scaffold_rejects_an_invalid_id(tmp_path: Path) -> None:
    code, _ = run(["scaffold", "module", "1bad", str(tmp_path / "x")])
    assert code == 2


def test_scaffold_solution_then_assemble_round_trip(tmp_path: Path) -> None:
    target = tmp_path / "demo"
    assert run(["scaffold", "solution", "demo", str(target)])[0] == 0
    code, text = run(["assemble", str(target / "solution.yaml"), "-m", str(target / "modules"),
                      "-c", str(target / "config.yaml"), "--check"])
    assert code == 0, text


def test_copied_case_runs_through_the_cli(tmp_path: Path) -> None:
    case = copy_case("c02-03", "baseline-missing-devsecops", tmp_path / "case")
    code, text = run(["assemble", str(case / "solution.yaml"), "-m", str(case / "modules"),
                      "--check"])
    assert code == 1
    assert "governance.devsecops" in text

