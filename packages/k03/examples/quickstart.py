"""K03 on its own: index three chunks, then search them. No database, no network.

Run from the repository root:

    uv run --no-sync python packages/k03/examples/quickstart.py

K03 needs two ports from other modules: a policy port (C04) that says which
project the caller may read, and an embedder (K02) that turns text into a vector.
This file supplies a small stand-in for each, so the block runs alone. In a real
solution C02 binds the real modules to the same two names.
"""

import hashlib
import math

from accel_k03.memory import create

DIMENSION = 64


class AllowOwnProject:
    """Stand-in for C04: the caller may read documents of its own project only."""

    def scope_filter(self, ctx, resource_type):
        return {"project_id": ctx["project_id"]}


class WordHashEmbedder:
    """Stand-in for K02: a deterministic bag-of-words vector, so results repeat."""

    model = {"name": "word-hash", "version": "1", "dimension": DIMENSION}

    def encode(self, ctx, texts, *, purpose="document"):
        return {"status": "success", "trace_id": ctx["trace_id"],
                "data": {"model": self.model, "vectors": [self._vector(t) for t in texts]}}

    @staticmethod
    def _vector(text):
        buckets = [0.0] * DIMENSION
        for word in text.lower().split():
            digest = hashlib.blake2b(word.encode("utf-8"), digest_size=4).digest()
            buckets[int.from_bytes(digest, "big") % DIMENSION] += 1.0
        norm = math.sqrt(sum(v * v for v in buckets)) or 1.0
        return [v / norm for v in buckets]


def context(project):
    """The part of a C01 ExecutionContext that K03 reads."""
    return {"request_id": "req-1", "trace_id": "trace-1", "project_id": project,
            "actor": {"id": "user-1", "type": "user"},
            "scopes": ["knowledge:read", "knowledge:write"]}


def chunks(document_id, texts):
    return [{"chunk_id": f"{document_id}:1:p{i}:0", "document_id": document_id, "version": 1,
             "locator": f"p{i}", "heading": "", "title": "Staff handbook", "text": text,
             "content_hash": "sha256:" + hashlib.sha256(text.encode("utf-8")).hexdigest()}
            for i, text in enumerate(texts, start=1)]


embedder = WordHashEmbedder()
index = create({"embedding_dimension": DIMENSION},
               {"knowledge.embed": embedder, "authz.policy": AllowOwnProject()})

acme, globex = context("acme"), context("globex")

# Index two chunks for project "acme" and one for project "globex".
acme_texts = ["refunds are paid within thirty days", "parking permits are issued by reception"]
index.upsert(acme, chunks("handbook", acme_texts), embedder.encode(acme, acme_texts)["data"])
globex_texts = ["refunds are paid within ninety days"]
index.upsert(globex, chunks("globex-rules", globex_texts), embedder.encode(globex, globex_texts)["data"])

# "acme" asks. The "globex" chunk matches the words just as well, but is never scored.
result = index.query(acme, {"text": "when are refunds paid", "top_k": 2})
print(result["status"])
for hit in result["data"]:
    print(f'{hit["score"]:.3f}  {hit["evidence"]["document_id"]} {hit["evidence"]["locator"]}  {hit["chunk"]["text"]}')

# A caller without the read scope is refused before anything else runs.
no_scope = dict(acme, scopes=[])
print(index.query(no_scope, {"text": "refunds", "top_k": 1})["error"]["code"])
