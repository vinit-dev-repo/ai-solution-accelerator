"""Lockfile: create, verify, and drift in every dimension it records."""

from __future__ import annotations

import json

import pytest
import yaml

from accel_config import ConfigError, DependencyLock, create_lock, lock_drift, verify_lock
from conftest import Tree


def _tree(tree: Tree) -> None:
    tree.module("C01", "contracts.core")
    tree.module("K01", "knowledge.ingest", requires={"contracts.core": "^0.1.0"})
    tree.solution(["C01", "K01"])


def test_create_records_versions_digests_waves_and_order(tree: Tree) -> None:
    _tree(tree)
    lock = create_lock(tree.root / "solution.yaml", tree.modules_dir)
    assert lock.build_order == ("C01", "K01")
    assert [m.module_id for m in lock.modules] == ["C01", "K01"]
    assert lock.module("K01").wave == 1 and lock.module("C01").wave == 0
    assert len(lock.module("C01").manifest_sha256) == 64
    assert lock.waves() == [["C01"], ["K01"]]


def test_lock_round_trips_through_its_file(tree: Tree) -> None:
    _tree(tree)
    lock = create_lock(tree.root / "solution.yaml", tree.modules_dir)
    path = tree.root / "accel.lock.json"
    lock.write(path)
    loaded = DependencyLock.load(path)
    assert loaded == lock
    assert path.read_text(encoding="utf-8") == lock.to_json()
    assert path.read_text(encoding="utf-8").endswith("\n")


def test_verify_passes_when_nothing_changed(tree: Tree) -> None:
    _tree(tree)
    path = tree.root / "accel.lock.json"
    create_lock(tree.root / "solution.yaml", tree.modules_dir).write(path)
    verify_lock(path, tree.root / "solution.yaml", tree.modules_dir)  # no raise


def test_manifest_reformatting_is_not_drift(tree: Tree) -> None:
    _tree(tree)
    path = tree.root / "accel.lock.json"
    create_lock(tree.root / "solution.yaml", tree.modules_dir).write(path)
    manifest = tree.modules_dir / "k01.yaml"
    data = yaml.safe_load(manifest.read_text(encoding="utf-8"))
    reordered = dict(reversed(list(data.items())))
    manifest.write_text(json.dumps(reordered, indent=7).replace("\n", "\r\n"), encoding="utf-8")
    verify_lock(path, tree.root / "solution.yaml", tree.modules_dir)  # no raise


def test_manifest_content_change_is_drift(tree: Tree) -> None:
    _tree(tree)
    path = tree.root / "accel.lock.json"
    create_lock(tree.root / "solution.yaml", tree.modules_dir).write(path)
    manifest = tree.modules_dir / "k01.yaml"
    data = yaml.safe_load(manifest.read_text(encoding="utf-8"))
    data["license"] = "Changed"
    manifest.write_text(yaml.safe_dump(data), encoding="utf-8")
    with pytest.raises(ConfigError) as caught:
        verify_lock(path, tree.root / "solution.yaml", tree.modules_dir)
    assert caught.value.code == "resource.conflict"
    assert [p.key for p in caught.value.problems] == ["modules.K01.manifest_sha256"]


def test_version_drift_and_solution_drift(tree: Tree) -> None:
    _tree(tree)
    lock = create_lock(tree.root / "solution.yaml", tree.modules_dir)
    tree.module("K01", "knowledge.ingest", requires={"contracts.core": "^0.1.0"},
                version="0.2.0")
    solution = tree.solution(["C01", ("K01", "0.2.0")], solution_id="other")
    keys = sorted(p.key for p in lock_drift(lock, solution, tree.modules_dir, "lock.json"))
    assert keys == ["modules.K01.version", "solution"]


def test_added_and_removed_modules_are_drift(tree: Tree) -> None:
    _tree(tree)
    lock = create_lock(tree.root / "solution.yaml", tree.modules_dir)
    tree.module("E01", "telemetry.core", requires={"contracts.core": "^0.1.0"})
    solution = tree.solution(["C01", "E01"])
    problems = lock_drift(lock, solution, tree.modules_dir)
    messages = {p.key: p.message for p in problems}
    assert "now part of the solution but is not locked" in messages["modules.E01"]
    assert "locked but no longer part of the solution" in messages["modules.K01"]


def test_unsupported_lock_version_is_reported(tree: Tree) -> None:
    _tree(tree)
    lock = create_lock(tree.root / "solution.yaml", tree.modules_dir)
    data = json.loads(lock.to_json())
    data["lock_version"] = "9.9.9"
    path = tree.root / "accel.lock.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    loaded = DependencyLock.load(path)
    [problem] = lock_drift(loaded, tree.root / "solution.yaml", tree.modules_dir)
    assert problem.key == "lock_version"


def test_malformed_lock_is_rejected(tree: Tree) -> None:
    path = tree.root / "accel.lock.json"
    path.write_text(json.dumps({"lock_version": "0.1.0"}), encoding="utf-8")
    with pytest.raises(ConfigError) as caught:
        DependencyLock.load(path)
    assert caught.value.kinds() == ["lock_invalid"]


def test_resolution_problem_surfaces_through_verify(tree: Tree) -> None:
    _tree(tree)
    lock = create_lock(tree.root / "solution.yaml", tree.modules_dir)
    tree.module("K01", "knowledge.ingest", requires={"contracts.core": "^9.0.0"})
    with pytest.raises(ConfigError) as caught:
        verify_lock(lock, tree.root / "solution.yaml", tree.modules_dir)
    assert caught.value.kinds() == ["incompatible_version"]
