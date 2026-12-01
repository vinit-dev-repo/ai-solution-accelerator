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
    """The model that made the vectors. The index refuses vectors from any other model."""

    name: str
    version: str
    dimension: int


class Embeddings(TypedDict):
    """One vector per chunk, in chunk order, with the model that produced them."""

    model: EmbeddingModel
    vectors: list[list[float]]


class SearchQuery(TypedDict):
    """A search request. ``top_k`` is 1 to 100; ``min_score`` defaults to -1 and must be between -1 and 1."""

    text: str
    top_k: int
    min_score: NotRequired[float]


class EvidenceRef(TypedDict):
    """Where a hit came from. K04 uses it for citations."""

    document_id: str
    version: int
    locator: str
    chunk_id: str
    title: str


class RankedHit(TypedDict):
    """One search result: the chunk, its cosine score, and its evidence reference."""

    chunk: Chunk
    score: float
    evidence: EvidenceRef


class Index(Protocol):
    """The write side of the index: store a document version's chunks, or delete them."""

    def upsert(self, ctx: Any, chunks: Sequence[Chunk], embeddings: Embeddings) -> dict[str, Any]: ...

    def delete(self, ctx: Any, document_id: str, version: int | None = None) -> dict[str, Any]: ...


class Search(Protocol):
    """The read side of the index: ranked search for a query text."""

    def query(self, ctx: Any, query: SearchQuery) -> dict[str, Any]: ...
