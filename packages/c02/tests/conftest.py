"""Shared helpers for the C02 test suite.

``tree`` builds a small solution tree in a temporary directory: module
manifests in ``modules/``, per-module config schemas in ``schemas/``, and a
solution manifest. Every module is built by ``accel_config.mocks``, so the
entrypoints are importable without extra paths.
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any, Iterable, Mapping

import pytest
import yaml

PACKAGE_DIR = Path(__file__).resolve().parents[1]
FIXTURES = PACKAGE_DIR / "fixtures"
MOCK_FACTORY = "accel_config.mocks:mock_module"
MOCK_HEALTH = "accel_config.mocks:mock_health"


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def copy_case(task: str, name: str, destination: Path) -> Path:
    """Copy one fixture case folder to ``destination`` (which must not exist)."""
    source = FIXTURES / task / "cases" / name
    shutil.copytree(source, destination)
    return destination


def fixture_cases(task: str) -> list[str]:
    """Names of the case folders of a task (for parametrize)."""
    return sorted(p.name for p in (FIXTURES / task / "cases").iterdir() if p.is_dir())


class Tree:
    """A solution tree under ``root``. Methods return the paths they wrote."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self.modules_dir = root / "modules"
        self.schemas_dir = root / "schemas"
        self.modules_dir.mkdir(parents=True, exist_ok=True)
        self.schemas_dir.mkdir(parents=True, exist_ok=True)

    def schema(self, module_id: str, schema: Mapping[str, Any] | None = None) -> str:
        """Write the config schema of a module; return its path relative to the manifest."""
        document = {"$schema": "https://json-schema.org/draft/2020-12/schema",
                    "type": "object", "properties": {}}
        if schema is not None:
            document.update(schema)
        path = self.schemas_dir / f"{module_id.lower()}.json"
        path.write_text(json.dumps(document, indent=2), encoding="utf-8")
        return f"../schemas/{path.name}"

    def module(self, module_id: str, capability: str | None, requires: Mapping[str, str] | None = None,
               *, version: str = "0.1.0", provides: Mapping[str, str] | None = None,
               providers: Mapping[str, Any] | None = None, schema: Mapping[str, Any] | None = None,
               entrypoint: str = MOCK_FACTORY, health: str = MOCK_HEALTH) -> Path:
        """Write ``modules/<id>.yaml``. ``capability`` is shorthand for a single ``provides``."""
        caps = dict(provides or {})
        if capability is not None:
            caps.setdefault(capability, "0.1.0")
        manifest: dict[str, Any] = {
            "manifest_version": "0.1.0",
            "module_id": module_id,
            "version": version,
            "provides": caps,
            "requires": dict(requires or {}),
            "config_schema": self.schema(module_id, schema),
            "entrypoint": entrypoint,
            "health": health,
            "events": [],
            "scopes": [],
            "license": "Proprietary",
        }
        if providers is not None:
            manifest["providers"] = dict(providers)
        path = self.modules_dir / f"{module_id.lower()}.yaml"
        path.write_text(yaml.safe_dump(manifest, sort_keys=False), encoding="utf-8")
        return path

    def solution(self, modules: Iterable[str | tuple[str, str] | Mapping[str, Any]],
                 *, policies: Mapping[str, Any] | None = None,
                 credentials: Mapping[str, str] | None = None,
                 environment: str = "development", solution_id: str = "demo") -> Path:
        """Write ``solution.yaml``. Entries: ``"K01"``, ``("K01", "0.1.0")`` or a full dict."""
        entries = []
        for item in modules:
            if isinstance(item, str):
                entries.append({"id": item, "version": "0.1.0"})
            elif isinstance(item, tuple):
                entries.append({"id": item[0], "version": item[1]})
            else:
                entries.append(dict(item))
        data = {"id": solution_id, "version": "0.1.0", "modules": entries,
                "policies": dict(policies or {}), "credentials": dict(credentials or {}),
                "environment": environment}
        path = self.root / "solution.yaml"
        path.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
        return path

    def config_file(self, data: Mapping[str, Any], name: str = "config.yaml") -> Path:
        path = self.root / name
        path.write_text(yaml.safe_dump(dict(data), sort_keys=False), encoding="utf-8")
        return path


@pytest.fixture
def tree(tmp_path: Path) -> Tree:
    """A fresh solution tree. Add modules, then ``tree.solution([...])``."""
    return Tree(tmp_path / "tree")


@pytest.fixture
def base_tree(tree: Tree) -> Tree:
    """A tree with C01 (contracts.core) and a solution listing it: the smallest valid one."""
    tree.module("C01", "contracts.core")
    tree.solution(["C01"])
    return tree
