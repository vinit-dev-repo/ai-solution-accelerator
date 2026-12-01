"""Workflow: from a question to a cited answer, with the three places it can stop.

Order taken from the code: B03 asks C04 first; M01 runs the agent; K04 searches (K03), then
A01 calls the model with the A07 hook before and after; K04 checks the markers; M01 stores
the turn and records the audit entry.
"""
from scene import Scene

c = Scene("workflow-answer", 1240, 590, "From a question to an answer you can check")

W, H = 245, 128
X = [20, 338, 656, 974]
TOP, LOW = 80, 290

# Top row, left to right.
c.node(X[0], TOP, W, H, "A person asks", ["A question in plain words", "Signed in to one project"], "person")
c.node(X[1], TOP, W, H, "Permission check", ["May this person ask here?", "Module: C04 authorization"],
       "shield", "action")
c.node(X[2], TOP, W, H, "Find the passages", ["Only this project's documents", "Modules: K03 search, K02"],
       "module", "action")
c.node(X[3], TOP, W, H, "Check the request", ["Guardrails run before the model", "Modules: A01 gateway, A07"],
       "shield", "action")

# Bottom row, right to left, so the path reads as one loop.
c.node(X[3], LOW, W, H, "The model answers", ["From the passages only", "Each claim carries a [n] marker"],
       "cloud", "action")
c.node(X[2], LOW, W, H, "Check the citations", ["Each [n] must match a passage", "Modules: A07, then K04"],
       "shield", "action")
c.node(X[1], LOW, W, H, "Save and record", ["Stores the turn and its sources", "Audit entry. Modules: M01, C09"],
       "file", "data")
c.node(X[0], LOW, W, H, "Answer with sources", ["Each source: document, version", "and the place in the document"],
       "person", "data")

mid_top, mid_low = TOP + H / 2, LOW + H / 2
for i, label in enumerate(["ask", "allowed", "passages"]):
    c.link([(X[i] + W, mid_top), (X[i + 1], mid_top)], label, (X[i] + W + 36, mid_top - 12), None)
    c.step(X[i] + W + 36, mid_top + 24, i + 1)
c.link([(X[3] + W / 2, TOP + H), (X[3] + W / 2, LOW)], "allowed", (X[3] + W / 2 + 44, 252), None)
c.step(X[3] + W / 2 - 24, 248, 4)
for n, (i, label) in enumerate([(3, "reply"), (2, "valid"), (1, "stored")], start=5):
    c.link([(X[i], mid_low), (X[i - 1] + W, mid_low)], label, (X[i] - 36, mid_low - 12), None)
    c.step(X[i] - 36, mid_low + 24, n)

c.note(20, 458, 1200, 112, [
    "No permission: the request is refused and nothing else runs.",
    "No passage found: the assistant says it cannot answer from the documents, and the model is not called.",
    "A marker that points at no passage: the reply is not shown; the assistant says it cannot answer instead.",
], title="Three places the flow stops, by design")

c.finish("A signed-in person asks a question. Authorization is checked first, then the passages closest to the "
         "question are found in that project's documents only. Guardrails check the request, the model answers "
         "from the passages with numbered markers, the markers are checked against the passages, the turn is "
         "stored with an audit entry, and the answer is returned with its sources. Without permission, without "
         "passages, or with an invalid marker, the flow stops.")
