"""C04 authorize: one decision, in the order policy.py runs it."""
from scene import Sequence

s = Sequence("c04-authorize-sequence", 1240, 640, "One authorize call, step by step", [
    ("Caller", "B03, K01, M01", "input"),
    ("C04 authorize()", "policy.py", "action"),
    ("Permission matrix", "matrix.py", "data"),
], margin=60, lifeline_end=500)

s.message(0, 1, 170, "authorize(ctx, action, resource)", 1, mono=True)
s.self_call(1, 200, "is the context a valid ExecutionContext?", 2)
s.message(1, 2, 262, "rule for this action", 3, mono=True)
s.message(2, 1, 298, "the rule's type and scope, or nothing", reply=True)
s.self_call(1, 334, "type, then project, then exact scope; any miss refuses", 4)
s.over(1, 2, 384, 44, ["Not in the matrix, another project, or a missing scope: auth.forbidden."])
s.message(1, 0, 470, "success: PolicyDecision, or failed with a code", 5, reply=True)

s.note(20, 530, 1200, 72, [
    "Every refusal is a failed Result, not an exception, and its reason never repeats another project's identifier.",
    "The scope must match exactly. There are no wildcard scopes.",
])

s.finish("UML sequence for one authorize call. The caller asks for a decision. C04 checks the context, looks up "
         "the action's rule in the permission matrix, then checks the resource type, the project and the exact "
         "scope. It returns a success Result with the decision, or a failed Result with the code of the first check "
         "that refused.")
