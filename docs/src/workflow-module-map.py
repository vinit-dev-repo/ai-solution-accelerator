"""Workflow: the 26 modules of the first slice, grouped by layer, with their state.

Teal is a built module; indigo is a minimal stand-in behind the real interface. The states
match the Status line of each package README (12 built, 14 stand-ins).
"""
from scene import Scene
from style_b_svg import MUTED, ROLE

c = Scene("workflow-module-map", 1240, 760, "The 26 modules of the first working slice")

BUILT, STUB = "data", "input"
LAYERS = [
    ("What people use", [("M01", "Conversation service", BUILT), ("B03", "Knowledge assistant", BUILT)]),
    ("AI", [("A01", "LLM gateway", BUILT), ("A02", "Prompt registry", STUB), ("A03", "Tools registry", STUB),
            ("A04", "Agent runtime", STUB), ("A05", "Conversation memory", STUB), ("A07", "Guardrails", STUB),
            ("A08", "Evaluations", BUILT)]),
    ("Knowledge", [("K01", "Document ingestion", BUILT), ("K02", "Chunks and embeddings", BUILT),
                   ("K03", "Vector search", BUILT), ("K04", "Cited answers (RAG)", BUILT)]),
    ("Core platform", [("C02", "Assembly", BUILT), ("C03", "Identity", STUB), ("C04", "Authorization", BUILT),
                       ("C05", "Secrets", STUB), ("C06", "Persistence", BUILT), ("C07", "Object storage", STUB),
                       ("C08", "Job queue", STUB), ("C09", "Audit trail", STUB), ("C10", "HTTP API", STUB)]),
    ("Operations and integration", [("E01", "Telemetry", STUB), ("E02", "Test kit", BUILT),
                                    ("E05", "Governance checks", STUB), ("I01", "Outbound HTTP", STUB)]),
]

CW, CH, GAP, PER_ROW = 224, 40, 12, 5
y = 70
for title, chips in LAYERS:
    rows = (len(chips) + PER_ROW - 1) // PER_ROW
    height = 38 + rows * (CH + 10) + 4
    c.panel(20, y, 1200, height, "")
    c.text(36, y + 24, title, 14, MUTED, "bold", "start")
    for i, (module, name, role) in enumerate(chips):
        cx = 36 + (i % PER_ROW) * (CW + GAP)
        cy = y + 38 + (i // PER_ROW) * (CH + 10)
        c.rect(cx, cy, CW, CH, role)
        c.text_rich(cx + 14, cy + 25, [(module, True), ("  " + name, False)], 14, ROLE[role][2], "start")
    y += height + 12

# Legend: colour is an extra cue; the words carry the meaning.
c.rect(20, y + 6, 30, 22, BUILT)
c.text(60, y + 22, "Built and tested (12)", 14, ROLE[BUILT][2], anchor="start")
c.rect(250, y + 6, 30, 22, STUB)
c.text(290, y + 22, "Minimal stand-in behind the real interface (14)", 14, ROLE[STUB][2], anchor="start")
c.text(1220, y + 22, "The design covers 64 modules; these 26 run the first solution end to end.", 13, MUTED,
       anchor="end")

c.finish("The 26 modules grouped in five layers: what people use (M01, B03), AI (A01 to A08), knowledge (K01 to "
         "K04), core platform (C02 to C10) and operations and integration (E01, E02, E05, I01). Twelve are built "
         "and tested; fourteen are minimal stand-ins behind the real interface.")
