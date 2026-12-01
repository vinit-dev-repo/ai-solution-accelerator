"""Workflow: one assistant, three ways to run it. Amber marks what changes from the panel before.

Facts from solutions/b03: solution.yaml (mock model, hashing embedder, memory stores),
solution.live.yaml (Claude, OpenAI embeddings at 1024 dimensions, memory stores) and
solution.postgres.yaml (the same models, C06 and K03 on PostgreSQL with pgvector).
"""
from scene import Scene
from style_b_svg import MUTED, ROLE

c = Scene("workflow-run-paths", 1240, 500, "One assistant, three ways to run it")

PW, PH, TOP = 386, 300, 70
PANELS = [
    ("1. Offline", "For tests and demos. No keys, no network.", [
        ("Model", "Built-in mock", "input"),
        ("Embeddings", "Word hashing, on this machine", "input"),
        ("Storage", "In memory", "input"),
    ]),
    ("2. Live models", "Real answers. Needs two API keys.", [
        ("Model", "Claude", "decision"),
        ("Embeddings", "OpenAI, 1024 dimensions", "decision"),
        ("Storage", "In memory", "input"),
    ]),
    ("3. With a database", "Runs in Docker Compose.", [
        ("Model", "Claude", "input"),
        ("Embeddings", "OpenAI, 1024 dimensions", "input"),
        ("Storage", "PostgreSQL 18 with pgvector", "decision"),
    ]),
]

for i, (title, caption, rows) in enumerate(PANELS):
    x = 20 + i * (PW + 20)
    c.panel(x, TOP, PW, PH, title)
    for r, (what, value, role) in enumerate(rows):
        y = TOP + 44 + r * 74
        c.rect(x + 20, y, PW - 40, 60, role)
        ink = ROLE[role][2]
        c.text(x + 36, y + 25, what, 13, ink, anchor="start")
        c.text(x + 36, y + 47, value, 16, ink, "bold", "start")
    c.text(x + PW / 2, TOP + PH - 16, caption, 13, MUTED)

c.note(20, 394, 1200, 86, [
    "The modules and the code are the same in all three. Only the manifest and its settings differ.",
    "Amber marks what changed from the panel before it. A new model or store is one more provider, chosen the same way.",
    "The same test suites run on all three paths.",
])

c.finish("Three panels show the same assistant run three ways. Offline uses a built-in mock model, word-hashing "
         "embeddings and in-memory storage. Live models switches to Claude and OpenAI embeddings. With a database "
         "keeps those models and moves storage to PostgreSQL 18 with pgvector. Only the manifest and settings "
         "differ between them.")
