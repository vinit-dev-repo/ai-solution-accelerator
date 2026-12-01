"""K03 ports: the vector index (write side) and search (read side)."""

from typing import Any, NotRequired, Protocol, Sequence, TypedDict


class Chunk(TypedDict):
    """K02's Chunk (see accel_k02.ports); ``title`` is an addition to DESIGN.md."""

    chunk_id: str
    document_id: str
    version: int
    locator: str
    heading: str
    title: str
    text: str
    content_hash: str


class EmbeddingModel(TypedDict):
    name: str
    version: str
    dimension: int


class Embeddings(TypedDict):
    model: EmbeddingModel
    vectors: list[list[float]]


class SearchQuery(TypedDict):
    text: str
    top_k: int
    min_score: NotRequired[float]


class EvidenceRef(TypedDict):
    document_id: str
    version: int
    locator: str
    chunk_id: str
    title: str


class RankedHit(TypedDict):
    chunk: Chunk
    score: float
    evidence: EvidenceRef


class Index(Protocol):
    def upsert(self, ctx: Any, chunks: Sequence[Chunk], embeddings: Embeddings) -> dict[str, Any]: ...

    def delete(self, ctx: Any, document_id: str, version: int | None = None) -> dict[str, Any]: ...


class Search(Protocol):
    def query(self, ctx: Any, query: SearchQuery) -> dict[str, Any]: ...
