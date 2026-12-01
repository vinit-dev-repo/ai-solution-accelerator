"""C04 overview: who asks for a decision, the checks it runs, the matrix it reads."""
from scene import Scene

c = Scene("c04-overview", 1240, 700, "C04 authorization: who asks, what it checks, what it returns")

# Callers (left). Facts: B03 assistant.py, K01, M01 http.py call authorize;
# K03 core.py calls scope_filter.
c.node(20, 80, 300, 100, "B03 assistant, K01, M01", ["Asks before each read or write"], "process")
c.node(20, 220, 300, 100, "K03 vector search", ["Asks for the project filter", "before it ranks the chunks"], "process")

# The authorizer (centre).
c.node(440, 80, 340, 240, "C04 Authorizer (policy.py)", [
    "Is the context a valid ExecutionContext?",
    "Is the action in the matrix? If not, refuse",
    "Does the resource type fit the action?",
    "Is the resource in the caller's project?",
    "Does the caller hold the exact scope?",
], "shield", "action")

# Port types and the matrix (right).
c.node(900, 80, 320, 100, "C01 accel_contracts", ["Result, ExecutionContext, errors"], "plug")
c.node(900, 220, 320, 100, "Permission matrix", ["Five actions, each with a scope", "Checked when the module starts"], "file", "data")

# Outputs (bottom).
c.node(20, 420, 300, 112, "PolicyDecision", ["success, with allowed and the scope", "Only when every check passes"], "process", "data")
c.node(440, 420, 340, 112, "Project filter", ["{project_id} of the caller's context", "No scope check in this call"], "process", "data")
c.node(900, 420, 320, 112, "Refusals as failed Results", ["auth.forbidden, auth.unauthenticated", "validation.invalid_input"], "shield", "error")

c.link([(320, 130), (440, 130)], "authorize", (380, 118), 1)
c.link([(320, 270), (440, 270)], "scope_filter", (380, 258))
c.link([(780, 130), (900, 130)], "uses", (840, 118), dashed=True)
c.link([(900, 270), (780, 270)], "rules", (840, 258), 2)
c.link([(480, 320), (480, 370), (170, 370), (170, 420)], "decision", (300, 392), 3)
c.link([(610, 320), (610, 420)], "filter", (672, 384))
c.link([(780, 300), (860, 300), (860, 476), (900, 476)], "")

c.note(20, 580, 1200, 100, [
    "Default deny: an action that is not in the matrix is refused, whatever scopes the caller holds.",
    "The project comes from the caller's context. A resource in another project is refused even with the right scope.",
    "scope_filter returns only the caller's project. It does not check scopes, so the caller still checks knowledge:read.",
])

c.finish("The B03 assistant, K01, M01 and the K03 search call the C04 authorizer. It refuses unless the context "
         "is valid, the action is in the permission matrix, the resource fits, it sits in the caller's project and "
         "the caller holds the exact scope. A decision comes back as a success Result, and a refusal as a failed "
         "Result. The scope filter always returns the caller's own project.")
