"""K03 query sequence: one successful ``query`` call, in the order ``core.py`` runs it."""
from scene import Sequence

s = Sequence("k03-query-sequence", 1240, 850, "One successful query, step by step", [
    ("K04 Retrieval", "the caller", "input"),
    ("K03 IndexService", "core.py", "action"),
    ("C04 Policy", "authz.policy", "input"),
    ("K02 Embedder", "knowledge.embed", "input"),
    ("Backend", "pgvector or memory", "data"),
], margin=30, lifeline_end=742)

s.message(0, 1, 180, "query(ctx, {text, top_k, min_score})", 1, mono=True)
s.self_call(1, 200, "check scope knowledge:read, then the input", 2)

s.message(1, 2, 280, 'scope_filter(ctx, "document")', 3, mono=True)
s.message(2, 1, 320, "{project_id}", reply=True, mono=True)
s.over(1, 2, 338, 44, ["No filter, or another project: policy.blocked. Nothing below runs."])

s.message(1, 3, 430, 'encode(ctx, [text], purpose="query")', 4, mono=True)
s.message(3, 1, 470, "{model, vectors}", reply=True, mono=True)
s.self_call(1, 490, "vector length must equal the index dimension", 5)

s.message(1, 4, 570, "index_model(ctx)", 6, mono=True)
s.message(4, 1, 610, "the model recorded for this index", reply=True)
s.message(1, 4, 660, "search(ctx, project_id, vector, top_k, min_score)", 7, mono=True)
s.message(4, 1, 700, "rows with scores, best first", reply=True)
s.message(1, 0, 736, "Result: success, ranked hits", 8, reply=True)

s.note(20, 758, 1200, 72, [
    "Each hit carries the chunk, its score and an EvidenceRef (document, version, locator, chunk id, title), so an answer can cite its source.",
    "An empty index returns success with no hits. An index built with another embedding model returns resource.conflict.",
])

s.finish("UML sequence for one successful K03 query. K04 calls query. The index service checks the scope and the "
         "input, asks the C04 policy port for the project filter, asks K02 to embed the query text, checks the vector "
         "length, reads the model recorded for the index from the backend, runs one ranked search limited to the "
         "project, and returns a success Result with ranked hits and evidence references.")
