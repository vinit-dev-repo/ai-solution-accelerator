"""C02 assemble: one call, in the order assembly.py runs it."""
from scene import Sequence

s = Sequence("c02-assemble-sequence", 1240, 800, "One assemble call, step by step", [
    ("Solution start-up", "B03 serve.py", "input"),
    ("C02 assemble", "assembly.py", "action"),
    ("Resolve", "lock.py, config.py", "action"),
    ("Baseline and providers", "baseline.py, capabilities.py", "action"),
    ("Enabled module", "its factory", "data"),
], margin=30, lifeline_end=724)

s.message(0, 1, 170, "assemble(solution, modules, config)", 1, mono=True)
s.message(1, 2, 212, "resolve_solution(), Config.resolve()", 2, mono=True)
s.message(2, 1, 250, "resolution and merged settings", reply=True)
s.message(1, 3, 300, "baseline_requirements(), select_provider()", 3, mono=True)
s.message(3, 1, 338, "floor plus configured extras; provider and entrypoint", reply=True)
s.over(1, 3, 360, 48, ["Problems from both steps are collected. Any problem: one ConfigError, nothing is built."])

s.message(1, 4, 448, "factory(config_section, ports), once per enabled module", 4, mono=True)
s.message(4, 1, 486, "the module instance, kept under its id", reply=True)
s.self_call(1, 512, "next module in build order, with only its ports", 5)

s.message(1, 0, 600, "Assembly: get(capability), health()", 6, reply=True, mono=True)

s.note(20, 640, 1200, 72, [
    "Build order puts each module after the modules it requires. A port is the instance of another module, already built.",
    "A factory that raises gives internal.error with its exception type only; assemble stops there.",
])

s.finish("UML sequence for one assemble call. The start-up code calls assemble. C02 resolves the solution and "
         "its settings, then checks the baseline and the chosen providers. If nothing is wrong, it calls each "
         "enabled module's factory in build order with that module's settings and ports, and returns an "
         "Assembly that gives out the instances by capability.")
