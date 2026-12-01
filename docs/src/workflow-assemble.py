"""Workflow: from a solution manifest to a running assistant (what C02 does at start-up)."""
from scene import Scene

c = Scene("workflow-assemble", 1240, 560, "From a short manifest to a running assistant")

W, H = 245, 150
X = [20, 338, 656, 974]
TOP = 80

c.node(X[0], TOP, W, H, "Solution manifest", ["Lists the modules to use", "Picks a provider for each",
                                              "A page of YAML, kept in git"], "file")
c.node(X[1], TOP, W, H, "Plan and check", ["Settings merged in three layers", "Each needed port has a provider",
                                           "The safety baseline is complete"], "process", "action")
c.node(X[2], TOP, W, H, "Build in order", ["In dependency order", "Each gets only its own ports",
                                           "Versions pinned by a lockfile"], "module", "action")
c.node(X[3], TOP, W, H, "Running assistant", ["A health report for each module", "Same manifest, same build",
                                              "on every machine"], "browser", "data")

mid = TOP + H / 2
for n, (i, label) in enumerate([(0, "read"), (1, "valid"), (2, "started")], start=1):
    c.link([(X[i] + W, mid), (X[i + 1], mid)], label, (X[i] + W + 36, mid - 12), None)
    c.step(X[i] + W + 36, mid + 24, n)

# The refusal path: planning problems stop everything before a single module is built.
c.node(X[1], 310, W, 106, "Refuses to start", ["Every problem listed together", "Nothing has been built"],
       "shield", "error")
c.link([(X[1] + W / 2, TOP + H), (X[1] + W / 2, 310)], "any problem", (X[1] + W / 2 + 58, 276), None)

c.note(X[2], 310, X[3] + W - X[2], 106, [
    "identity, authorization, audit trail, telemetry, governance",
    "checks, and guardrails whenever a model is used.",
    "Settings can add to this list. They can never shorten it.",
], title="The safety baseline, held in code")

c.note(20, 446, 1200, 94, [
    "Mistakes surface at start-up, in one list, and never in front of a user.",
    "Changing a model or a database is a change to the manifest and its settings, not to the code.",
    "The three setting layers: the module's defaults, then the project file, then environment variables.",
])

c.finish("A solution manifest lists modules and their providers. The assembly runtime merges settings, checks that "
         "every required port has a provider and that the safety baseline is complete, then builds each module "
         "in dependency order with only its own ports, giving a running assistant with a health report. Any "
         "planning problem stops the start with all problems listed and nothing built.")
