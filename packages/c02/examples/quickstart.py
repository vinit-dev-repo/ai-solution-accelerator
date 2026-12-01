"""C02 on its own: scaffold a small solution, assemble it, then break the baseline rule.

No database, no network, no other module is needed: the scaffold writes its own
mock modules. Run from the repository root:

    uv run --no-sync python packages/c02/examples/quickstart.py

The first assembly passes. The second adds a capability that no module provides
to the configuration, so planning fails before anything is built.
"""

import tempfile
from pathlib import Path

from accel_config.assembly import assemble, plan_assembly
from accel_config.errors import ConfigError
from accel_config.scaffold import scaffold_solution

with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp) / "demo"
    scaffold_solution("demo", root, "S01")
    solution = root / "solution.yaml"
    modules = [root / "modules"]

    assembly = assemble(solution, modules, env={})
    print("build order:", ", ".join(assembly.order))
    print("capabilities:", ", ".join(assembly.capabilities()))
    print("health:", assembly.health()["status"])
    print("echo provider:", type(assembly.get("s01.example")).__name__)

    try:
        plan_assembly(solution, modules, env={"ACCEL__C02__BASELINE_CAPABILITIES": '["llm.gateway"]'})
    except ConfigError as exc:
        print("refused:", exc.problems[0].kind)
        print("  ", exc.problems[0].message)
