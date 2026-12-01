"""K03 overview: who calls the index, what the shared service checks, where rows live."""
from scene import Scene

c = Scene("k03-overview", 1240, 700, "K03 Vector search: who calls it, what it checks, where the rows live")

# Callers (left). Facts: K04 calls query; the B03 indexer calls upsert and delete.
c.node(20, 80, 300, 100, "K04 Retrieval", ["Asks a question for one project"], "module")
c.node(20, 220, 300, 100, "B03 Indexer", ["Adds and removes document chunks"], "module")

# The shared service (centre): everything that must hold for every backend.
c.node(440, 80, 340, 240, "K03 IndexService (core.py)", [
    "The same checks for both providers:",
    "Scope on the caller's context",
    "Input shape and limits",
    "Project filter from the policy port",
    "One dimension and one model per index",
    "Returns a C01 Result every time",
], "process", "action")

# Ports K03 requires (right).
c.node(900, 80, 320, 100, "C04 authz.policy", ['scope_filter(ctx, "document")'], "shield", mono=(0,))
c.node(900, 220, 320, 100, "K02 knowledge.embed", ['encode(ctx, [text], purpose="query")'], "plug", mono=(0,))

# Providers (bottom): one is chosen in the solution manifest.
c.node(20, 420, 300, 112, "memory provider", ["Exact cosine search in process", "Offline tests and the offline demo"],
       "terminal", "action")
c.node(440, 420, 340, 112, "default provider (pgvector.py)", ["Cosine distance in PostgreSQL",
                                                              "Creates and migrates its own tables"],
       "process", "action")
c.store(900, 404, 320, 144, "PostgreSQL with pgvector", ["k03_chunks, k03_index", "k03_migrations"])

c.link([(320, 130), (440, 130)], "query", (380, 118), 1)
c.link([(320, 270), (440, 270)], "upsert, delete", (380, 258))
c.link([(780, 130), (900, 130)], "project filter", (840, 118), 2)
c.link([(780, 270), (900, 270)], "embed the text", (840, 258), 3)
c.link([(610, 320), (610, 420)], "ranked search", (678, 384), 4)
c.link([(520, 320), (520, 370), (170, 370), (170, 420)], "or provider: memory", (345, 392))
c.link([(780, 476), (900, 476)], "SQL via C06 raw()", (840, 464), 5)

c.note(20, 580, 1200, 100, [
    "The project filter is in the same statement that ranks by distance, so another project's chunks are never scored.",
    "No usable filter from the policy port returns policy.blocked: the query fails closed.",
    "An index holds one embedding model and one dimension. Another model returns resource.conflict until the index is rebuilt.",
])

c.finish("K04 Retrieval calls query and the B03 indexer calls upsert and delete on the K03 index service. "
         "The service checks the caller's scope and input, takes the project filter from the C04 policy port, "
         "embeds the query text through K02, and runs one ranked search in the chosen provider: pgvector on "
         "PostgreSQL through C06, or exact search in memory. A missing filter fails closed with policy.blocked.")
