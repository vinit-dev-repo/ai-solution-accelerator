"""Test doubles for K03. Nothing from another module is imported."""

from __future__ import annotations

import hashlib
import math
from typing import Any, Sequence

DEFAULT_DIMENSION = 64


def ctx(project: str = "acme", scopes: Sequence[str] = ("knowledge:read", "knowledge:write")) -> dict:
    return {
        "request_id": "req-0001",
        "trace_id": "trace-0001",
        "project_id": project,
        "actor": {"id": "user-1", "type": "user"},
        "scopes": list(scopes),
    }


def vector_for(text: str, dimension: int) -> list[float]:
    """Deterministic bag-of-words vector, L2-normalised (stands in for K02)."""
    buckets = [0.0] * dimension
    for word in text.lower().split():
        digest = hashlib.blake2b(word.encode("utf-8"), digest_size=4).digest()
        buckets[int.from_bytes(digest, "big") % dimension] += 1.0
    norm = math.sqrt(sum(v * v for v in buckets)) or 1.0
    return [v / norm for v in buckets]


class FakePolicy:
    """C04 stand-in. mode: allow | none (returns None) | other (another project) | empty (no project)."""

    def __init__(self, mode: str = "allow") -> None:
        self.mode = mode

    def scope_filter(self, ctx_: dict, resource_type: str) -> Any:
        if self.mode == "none":
            return None
        if self.mode == "other":
            return {"project_id": "globex"}
        if self.mode == "empty":
            return {"project_id": ""}
        return {"project_id": ctx_["project_id"]}


class FakeEmbedder:
    """K02 stand-in. Records the ``purpose`` of every call."""

    def __init__(self, dimension: int = DEFAULT_DIMENSION, name: str = "fake-embed", version: str = "1") -> None:
        self.dimension = dimension
        self.name = name
        self.version = version
        self.purposes: list[str] = []

    def model(self) -> dict:
        return {"name": self.name, "version": self.version, "dimension": self.dimension}

    def encode(self, ctx_: dict, texts: Sequence[str], *, purpose: str = "document") -> dict:
        self.purposes.append(purpose)
        vectors = [vector_for(text, self.dimension) for text in texts]
        return {"status": "success", "trace_id": ctx_["trace_id"],
                "data": {"model": self.model(), "vectors": vectors}}


def chunks_for(document_id: str, version: int, texts: Sequence[str], title: str = "Policy") -> list[dict]:
    return [{
        "chunk_id": f"{document_id}:{version}:p{i + 1}:0",
        "document_id": document_id,
        "version": version,
        "locator": f"p{i + 1}",
        "heading": "",
        "title": title,
        "text": text,
        "content_hash": "sha256:" + hashlib.sha256(text.encode("utf-8")).hexdigest(),
    } for i, text in enumerate(texts)]


def index_doc(service, ctx_: dict, document_id: str, version: int, texts: Sequence[str],
              embedder: FakeEmbedder | None = None, title: str = "Policy") -> dict:
    """Embed ``texts`` with ``embedder`` and upsert them as one document version."""
    embedder = embedder or FakeEmbedder()
    chunks = chunks_for(document_id, version, texts, title)
    encoded = embedder.encode(ctx_, list(texts), purpose="document")
    return service.upsert(ctx_, chunks, encoded["data"])
