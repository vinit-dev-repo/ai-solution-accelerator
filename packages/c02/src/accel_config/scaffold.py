"""Scaffold generator (C02-05, re-scoped in the v0.2 review to C01 + C02).

``scaffold_module`` writes a module skeleton that follows the repository
convention and passes the C01 conformance kit as generated.
``scaffold_solution`` writes a solution that assembles against mock providers.

Output is deterministic: the same arguments always produce the same files.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from accel_contracts import is_valid

from .errors import ConfigError, Problem

SAMPLE_MODULE_ID = "S01"
BASELINE_MOCK_ID = "MOCK01"
BASELINE_MOCK_DIR = "baseline-mock"


def _slug(module_id: str) -> str:
    """Lower-case, underscore-separated form of a module id, used in package and folder names."""
    return re.sub(r"[^a-z0-9]+", "_", module_id.lower()).strip("_")


def _check_target(directory: Path) -> None:
    """Raise ``target_not_empty`` unless the directory is absent or empty, so no file is overwritten."""
    if directory.exists() and (not directory.is_dir() or any(directory.iterdir())):
        raise ConfigError("cannot scaffold", [Problem(
            "target_not_empty", "target exists and is not an empty directory",
            file=directory.as_posix())])


def _write(directory: Path, files: dict[str, str]) -> list[str]:
    """Write each file under ``directory`` with LF newlines; return the sorted relative paths."""
    for relative in sorted(files):
        path = directory / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(files[relative], encoding="utf-8", newline="\n")
    return sorted(files)


def _json(data: object) -> str:
    """JSON text with two-space indent and a final newline."""
    return json.dumps(data, indent=2) + "\n"


def module_files(module_id: str, capability: str | None = None) -> dict[str, str]:
    """Relative path -> content of a module skeleton."""
    if not is_valid("common#/$defs/ModuleId", module_id):
        raise ConfigError("cannot scaffold", [Problem(
            "invalid_argument", "not a valid module id (letter first, then 1-63 letters, "
            "digits, '_' or '-'), for example K07", key="ID")])
    slug = _slug(module_id)
    # Without an explicit capability the module gets a placeholder name in its own namespace.
    capability = capability or f"{slug}.example"
    if not is_valid("common#/$defs/CapabilityName", capability):
        raise ConfigError("cannot scaffold", [Problem(
            "invalid_argument", "not a valid capability name (lower-case dotted, "
            "for example knowledge.ingest)", key="--capability")])
    package, mocks, task = f"accel_{slug}", f"accel_{slug}_mocks", f"{slug}-01"
    success = {"status": "success", "trace_id": "trace-0001", "data": {"text": "mock ping"}}
    return {
        "module.yaml": f"""\
# {module_id}: describe the module in one line.
manifest_version: 0.1.0
module_id: {module_id}
version: 0.1.0
provides:
  {capability}: 0.1.0
requires:
  contracts.core: "^0.1.0"
config_schema: config.schema.json
entrypoint: {package}:create
health: {package}:health
# Providers a solution can select with `provider:`; `capabilities` are the
# flags each one supports (checked before anything is instantiated).
providers:
  default:
    capabilities: [echo]
  mock:
    entrypoint: {mocks}:create
    health: {mocks}:health
    capabilities: [echo]
events: []
scopes: []
license: Proprietary
""",
        "config.schema.json": _json({
            "$schema": "https://json-schema.org/draft/2020-12/schema",
            "title": f"{module_id}Config",
            "description": "Settings of this module. Mark secrets with \"x-secret\": true; "
                           "they must be secret:// references.",
            "type": "object",
            "properties": {
                "greeting": {"type": "string", "minLength": 1, "default": "hello"},
                "max_items": {"type": "integer", "minimum": 1, "default": 10},
            },
        }),
        "pyproject.toml": f"""\
[project]
name = "{package.replace('_', '-')}"
version = "0.1.0"
requires-python = ">=3.11"

[tool.pytest.ini_options]
testpaths = ["tests"]
# accel_contract_tools (C01) must be installed or on PYTHONPATH.
pythonpath = ["src", "mocks"]
""",
        f"src/{package}/__init__.py": f'''\
"""{module_id}: real provider. Replace the example behaviour with the module's own."""

from __future__ import annotations

from typing import Any, Mapping

__version__ = "0.1.0"


class Module:
    """Built by ``create``; receives its config section and the ports it requires."""

    def __init__(self, config: Mapping[str, Any], ports: Mapping[str, Any]) -> None:
        self.greeting = config.get("greeting", "hello")
        self.contracts = ports.get("contracts.core")

    def echo(self, trace_id: str, text: str) -> dict[str, Any]:
        """Return a C01 Result with status ``success``."""
        return {{"status": "success", "trace_id": trace_id,
                "data": {{"text": f"{{self.greeting}} {{text}}"}}}}


def create(config: Mapping[str, Any], ports: Mapping[str, Any]) -> Module:
    """Entrypoint named in module.yaml: ``(config_section, ports) -> instance``."""
    return Module(config, ports)


def health(module: Module) -> dict[str, str]:
    return {{"status": "ok"}}
''',
        f"mocks/{mocks}/__init__.py": f'''\
"""{module_id}: mock provider. Deterministic, no I/O. Select it with ``provider: mock``."""

from __future__ import annotations

from typing import Any, Mapping


class MockModule:
    def echo(self, trace_id: str, text: str) -> dict[str, Any]:
        return {{"status": "success", "trace_id": trace_id, "data": {{"text": f"mock {{text}}"}}}}


def create(config: Mapping[str, Any], ports: Mapping[str, Any]) -> MockModule:
    return MockModule()


def health(module: MockModule) -> dict[str, str]:
    return {{"status": "ok"}}
''',
        f"fixtures/{task}/valid/result.echo-success.json": _json({
            "schema": "result",
            "description": "What echo returns from the mock provider.",
            "data": success,
        }),
        f"fixtures/{task}/invalid/result.failed-without-error.json": _json({
            "schema": "result",
            "description": "A failed Result must carry an error.",
            "data": {"status": "failed", "trace_id": "trace-0001"},
        }),
        "tests/contract/test_contract_conformance.py": """\
from accel_contract_tools.testing import make_conformance_test

test_contract_conformance = make_conformance_test(__file__)
""",
        "tests/unit/test_mock_provider.py": f"""\
from {mocks} import create, health


def test_mock_provider_is_deterministic():
    module = create({{}}, {{}})
    assert module.echo("trace-0001", "ping") == {json.dumps(success)}
    assert health(module) == {{"status": "ok"}}
""",
        "tests/integration/test_factory.py": f"""\
from {package} import create, health


def test_factory_uses_config_and_ports():
    module = create({{"greeting": "hi"}}, {{"contracts.core": object()}})
    assert module.echo("trace-0001", "there")["data"] == {{"text": "hi there"}}
    assert health(module) == {{"status": "ok"}}
""",
        "tests/security/test_no_literal_secrets.py": """\
import json
from pathlib import Path

from accel_contract_tools.conformance import scan_for_secrets


def test_config_schema_holds_no_literal_secrets():
    schema = json.loads((Path(__file__).parents[2] / "config.schema.json").read_text("utf-8"))
    assert scan_for_secrets(schema) == []
""",
        "README.md": f"""\
# {module_id}

One paragraph: what this module is for.

- Provides `{capability}` 0.1.0, requires `contracts.core` ^0.1.0 (see `module.yaml`).
- Settings: `config.schema.json`. Override with `ACCEL__{module_id.upper().replace('-', '_')}__<KEY>`.
- Providers: `default` (`src/{package}`), `mock` (`mocks/{mocks}`).

## Layout

| Path | What it is |
|---|---|
| `module.yaml` | ModuleManifest |
| `config.schema.json` | JSON Schema of this module's config section |
| `src/{package}/` | real provider |
| `mocks/{mocks}/` | mock provider |
| `fixtures/{task}/{{valid,invalid}}/` | golden fixtures in the C01 fixture format |
| `tests/{{unit,contract,integration,security}}/` | pytest suites |

## Run the tests

```sh
python -m pytest -q
```

`accel_contract_tools` (C01) must be importable.
""",
        "CHANGELOG.md": f"""\
# Changelog

## 0.1.0

- Scaffolded {module_id}.
""",
    }


def scaffold_module(module_id: str, directory: Path | str,
                    capability: str | None = None) -> list[str]:
    """Create a module skeleton in ``directory``; return the relative paths written."""
    directory = Path(directory)
    # Text is built first, and the target is checked before anything is written, so a bad
    # argument or a non-empty folder leaves the disk untouched.
    files = module_files(module_id, capability)
    _check_target(directory)
    return _write(directory, files)


def scaffold_solution(solution_id: str, directory: Path | str,
                      module_id: str = SAMPLE_MODULE_ID) -> list[str]:
    """Create a solution that assembles against mocks; return the relative paths written.

    It holds a solution manifest, a project config file and a ``modules``
    folder with a sample module (selected with ``provider: mock``), a mock
    provider of ``contracts.core`` and a mock provider of the other
    unconditional baseline capabilities, so the scaffold assembles as written.
    """
    directory = Path(directory)
    if not is_valid("common#/$defs/Id", solution_id):
        raise ConfigError("cannot scaffold", [Problem(
            "invalid_argument", "not a valid solution id (1-128 letters, digits, '.', '_', "
            "':' or '-')", key="ID")])
    slug = _slug(module_id)
    # The sample module goes in its own folder. The other two modules are fixed mocks written below.
    files = {f"modules/{slug}/{name}": text for name, text in module_files(module_id).items()}
    files.update({
        "solution.yaml": f"""\
# Solution manifest (C01 SolutionManifest). Every module is pinned to an exact version.
id: {solution_id}
version: 0.1.0
modules:
  - id: C01
    version: 0.1.0
  - id: {BASELINE_MOCK_ID}
    version: 0.1.0
  - id: {module_id}
    version: 0.1.0
    provider: mock
    capabilities: [echo]
policies:
  max_agent_steps: 10
  max_attempts: 3
  feature_flags: {{}}
credentials: {{}}
environment: development
""",
        "config.yaml": f"""\
# Project config file: one top-level key per module id.
{module_id}:
  greeting: hello from {solution_id}
""",
        "modules/c01-mock/module.yaml": """\
# Mock provider of contracts.core for scaffolds and tests.
manifest_version: 0.1.0
module_id: C01
version: 0.1.0
provides:
  contracts.core: 0.1.0
requires: {}
config_schema: config.schema.json
entrypoint: accel_config.mocks:contracts_core
health: accel_config.mocks:contracts_core_health
events: []
scopes: []
license: Proprietary
""",
        "modules/c01-mock/config.schema.json": _json({
            "$schema": "https://json-schema.org/draft/2020-12/schema",
            "title": "C01MockConfig",
            "type": "object",
            "properties": {},
        }),
        f"modules/{BASELINE_MOCK_DIR}/module.yaml": f"""\
# Mock provider of the baseline capabilities that have no real module yet (C03, C04, C09,
# E01, E05). Remove it once the real modules are in the solution: the baseline rule then
# finds one provider per capability, and two providers would be a duplicate_provider.
manifest_version: 0.1.0
module_id: {BASELINE_MOCK_ID}
version: 0.1.0
provides:
  identity.authn: 0.1.0
  authz.policy: 0.1.0
  audit.sink: 0.1.0
  telemetry.core: 0.1.0
  governance.devsecops: 0.1.0
requires: {{}}
config_schema: config.schema.json
entrypoint: accel_config.mocks:mock_module
health: accel_config.mocks:mock_health
events: []
scopes: []
license: Proprietary
""",
        f"modules/{BASELINE_MOCK_DIR}/config.schema.json": _json({
            "$schema": "https://json-schema.org/draft/2020-12/schema",
            "title": "BaselineMockConfig",
            "type": "object",
            "properties": {},
        }),
        "README.md": f"""\
# {solution_id}

A scaffolded solution that assembles against mock providers.

The baseline rule (C02) requires an enabled provider for `contracts.core`, `identity.authn`,
`authz.policy`, `audit.sink`, `telemetry.core` and `governance.devsecops`. The scaffold
provides them with `modules/c01-mock` and `modules/{BASELINE_MOCK_DIR}`.

```sh
python -m accel_config config validate solution.yaml --modules modules --config config.yaml
python -m accel_config config show     solution.yaml --modules modules --config config.yaml
python -m accel_config lock create     solution.yaml --modules modules -o accel.lock.json
python -m accel_config lock verify     accel.lock.json solution.yaml --modules modules
python -m accel_config assemble        solution.yaml --modules modules --config config.yaml
```

`modules/c01-mock` is a mock provider of `contracts.core`; `modules/{slug}` is a sample
module selected with `provider: mock`. Replace them with real modules as they arrive.
""",
    })
    _check_target(directory)
    return _write(directory, files)
