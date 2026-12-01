"""C02 overview: who asks for an assembly, what the assembly does, what it reads and returns."""
from scene import Scene

c = Scene("c02-overview", 1240, 700, "C02 assembly: who calls it, what it checks, what it builds")

# Callers (left). Facts: solutions/b03/serve.py and serve_demo.py call assemble;
# the accel CLI (cli.py) runs assemble, assemble --check, lock create and config.
c.node(20, 80, 300, 100, "B03 server", ["Calls assemble at start-up", "serve.py and serve_demo.py"], "process")
c.node(20, 220, 300, 100, "accel command line", ["assemble, lock, config, scaffold", "Exit 0 ok, 1 failed, 2 usage"], "terminal")

# The planner and builder (centre).
c.node(440, 80, 340, 240, "C02 assembly (assembly.py)", [
    "Plan first: nothing is built yet",
    "Merge settings, check the baseline",
    "Pick providers, resolve entrypoints",
    "Then build each enabled module",
    "Return an Assembly with the instances",
], "process", "action")

# Inputs and the one C01 package C02 uses (right).
c.node(900, 80, 320, 100, "C01 accel_contracts", ["ContractError, schemas", "Manifest and settings checks"], "plug")
c.node(900, 220, 320, 100, "Files and environment", ["solution.yaml, module.yaml", "config.yaml, ACCEL__ variables"], "file")

# Outputs (bottom).
c.node(20, 420, 300, 112, "Lockfile (lock.py)", ["Written by accel lock create", "Checked by accel lock verify"],
       "file", "data")
c.node(440, 420, 340, 112, "Enabled modules", ["Built in dependency order", "Each gets its settings and ports"],
       "module", "action")
c.node(900, 420, 320, 112, "Health report", ["ok or degraded for each module", "Asked for by the caller"],
       "process", "data")

c.link([(320, 130), (440, 130)], "assemble", (380, 118), 1)
c.link([(900, 270), (780, 270)], "read", (840, 258), 2)
c.link([(780, 130), (900, 130)], "uses", (840, 118), dashed=True)
c.link([(610, 320), (610, 420)], "build", (672, 384), 3)
c.link([(170, 320), (170, 420)], "lock create", (248, 384))
c.link([(780, 476), (900, 476)], "health()", (840, 464))

c.note(20, 580, 1200, 100, [
    "Every problem found while planning is reported together, and nothing is built when any is found.",
    "The baseline floor is code: configuration can add required capabilities, never remove one.",
    "A factory that raises is reported as internal.error with its exception type only, never its message.",
])

c.finish("The B03 server and the accel command line call the C02 assembly. It reads the solution and module "
         "files and the settings, checks every problem before any module is built, then builds the enabled "
         "modules in dependency order. The lockfile is written by a separate lock command, and the caller can "
         "ask the assembly for a health report.")
