"""The index service shared by both providers.

Everything that must hold for every backend lives here: the context checks,
the project filter (fail closed), the dimension and model checks, and the
query flow. A backend only stores rows and runs one ranked search that takes
the project filter as an argument; it never sees an unfiltered query.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from typing import Any, Protocol

from accel_contracts import ContractError

from .results import failed, success

WRITE = "knowledge:write"
READ = "knowledge:read"
CHUNK_FIELDS = ("chunk_id", "document_id", "version", "locator", "heading", "title", "text", "content_hash")


class Backend(Protocol):
    """What a provider must do: store rows, delete them, and run one ranked search that takes the project filter."""

    def index_model(self, ctx) -> dict | None:
        """The model recorded for this index, or None when the index is empty."""

    def upsert(self, ctx, project_id: str, chunks: list[dict], vectors: list[list[float]],
               model: dict) -> int:
        """Store the chunks and their vectors for one project. Returns the number of rows written."""
        ...

    def delete(self, ctx, project_id: str, document_id: str, version: int | None) -> int:
        """Remove a document's rows, or only one version of it. Returns the number of rows removed."""
        ...

    def search(self, ctx, project_id: str, vector: list[float], top_k: int,
               min_score: float) -> list[tuple[dict, float]]:
        """Return up to ``top_k`` (row, score) pairs from this project, best first, at or above ``min_score``."""
        ...


class BackendConflict(Exception):
    """The stored index state disagrees with the request (model or dimension)."""


class IndexService:
    """The index that both providers use. The checks that must hold for every backend run here, not in the backend."""

    def __init__(self, dimension: int, backend: Backend, embedder: Any, policy: Any) -> None:
        self._dimension = dimension
        self._backend = backend
        self._embedder = embedder
        self._policy = policy

    # --- Index ---------------------------------------------------------------

    def upsert(self, ctx, chunks, embeddings) -> dict:
        """Write one document version's chunks and vectors. Returns ``success`` with the row count.

        Needs the ``knowledge:write`` scope. A model or dimension that does not match the index gives a failed result.
        """
        if WRITE not in ctx.get("scopes", []):
            return failed(ctx, "auth.forbidden", f"missing scope {WRITE}")
        checked = self._check_chunks(ctx, chunks, embeddings)
        if isinstance(checked, dict):
            return checked
        vectors, model = checked
        try:
            count = self._backend.upsert(ctx, ctx["project_id"], list(chunks), vectors, model)
        except BackendConflict as exc:
            return failed(ctx, "resource.conflict", str(exc))
        except Exception as exc:
            return self._backend_failure(ctx, exc)
        return success(ctx, count)

    def delete(self, ctx, document_id: str, version: int | None = None) -> dict:
        """Remove a document's chunks, or only the given version. Returns ``success`` with the number removed."""
        if WRITE not in ctx.get("scopes", []):
            return failed(ctx, "auth.forbidden", f"missing scope {WRITE}")
        if not isinstance(document_id, str) or not document_id:
            return failed(ctx, "validation.invalid_input", "document_id must be a non-empty string")
        if version is not None and (not isinstance(version, int) or version < 1):
            return failed(ctx, "validation.invalid_input", "version must be a positive integer")
        try:
            return success(ctx, self._backend.delete(ctx, ctx["project_id"], document_id, version))
        except Exception as exc:
            return self._backend_failure(ctx, exc)

    # --- Search --------------------------------------------------------------

    def query(self, ctx, query) -> dict:
        """Find the chunks closest to the query text in the caller's project.

        Returns ``success`` with a list of hits. ``top_k`` is 1 to 100 and ``min_score`` is -1 to 1 (default -1).
        Needs the ``knowledge:read`` scope.
        """
        if READ not in ctx.get("scopes", []):
            return failed(ctx, "auth.forbidden", f"missing scope {READ}")
        if not isinstance(query, Mapping):
            return failed(ctx, "validation.invalid_input", "query must be an object")
        text = query.get("text")
        top_k = query.get("top_k")
        min_score = query.get("min_score", -1.0)
        if not isinstance(text, str) or not text.strip():
            return failed(ctx, "validation.invalid_input", "query text must be a non-empty string")
        if not isinstance(top_k, int) or isinstance(top_k, bool) or not 1 <= top_k <= 100:
            return failed(ctx, "validation.invalid_input", "top_k must be between 1 and 100")
        if not _is_number(min_score) or not -1.0 <= float(min_score) <= 1.0:
            return failed(ctx, "validation.invalid_input", "min_score must be between -1 and 1")

        # The project comes from the policy port, never from the request. No usable filter means no search.
        project_id = self._project_filter(ctx)
        if project_id is None:
            return failed(ctx, "policy.blocked", "no usable project filter from the policy port; failing closed")
        if self._embedder is None:
            return failed(ctx, "dependency.unavailable", "knowledge.embed is not bound")

        encoded = self._embedder.encode(ctx, [text], purpose="query")
        if encoded.get("status") != "success":
            return encoded
        model = encoded["data"]["model"]
        vector = encoded["data"]["vectors"][0]
        # Vectors of different sizes cannot be compared, so the size is checked before any search.
        if model["dimension"] != self._dimension or len(vector) != self._dimension:
            return failed(ctx, "validation.invalid_input",
                          f"query embedding has dimension {len(vector)}; the index is {self._dimension}")

        try:
            indexed = self._backend.index_model(ctx)
            # An empty index has no model yet, so there is nothing to rank.
            if indexed is None:
                return success(ctx, [])
            # Vectors from another model are not comparable with the query, so the search stops here.
            if (indexed["name"], indexed["version"]) != (model["name"], model["version"]):
                return failed(ctx, "resource.conflict",
                              "the index was built with another embedding model; reindex first")
            rows = self._backend.search(ctx, project_id, vector, top_k, float(min_score))
        except Exception as exc:
            return self._backend_failure(ctx, exc)
        return success(ctx, [_hit(row, score) for row, score in rows])

    # --- helpers -------------------------------------------------------------

    def _project_filter(self, ctx) -> str | None:
        """The project the policy port allows, or None (fail closed)."""
        if self._policy is None:
            return None
        try:
            flt = self._policy.scope_filter(ctx, "document")
        except Exception:
            # Any error from the policy port means no filter, so the search is refused rather than run unfiltered.
            return None
        if not isinstance(flt, Mapping):
            return None
        project = flt.get("project_id")
        if not isinstance(project, str) or not project or project != ctx["project_id"]:
            return None
        return project

    def _check_chunks(self, ctx, chunks, embeddings):
        """Check an upsert's chunks and vectors. Returns ``(vectors, model)``, or a failed result."""
        if not isinstance(chunks, Sequence) or not chunks:
            return failed(ctx, "validation.invalid_input", "chunks must be a non-empty list")
        if not isinstance(embeddings, Mapping) or not isinstance(embeddings.get("model"), Mapping):
            return failed(ctx, "validation.invalid_input", "embeddings need a model")
        model = {"name": embeddings["model"].get("name"), "version": embeddings["model"].get("version"),
                 "dimension": embeddings["model"].get("dimension")}
        if not (isinstance(model["name"], str) and isinstance(model["version"], str)
                and isinstance(model["dimension"], int)):
            return failed(ctx, "validation.invalid_input", "embedding model needs name, version and dimension")
        if model["dimension"] != self._dimension:
            return failed(ctx, "validation.invalid_input",
                          f"embedding dimension {model['dimension']} does not match the index ({self._dimension})")
        vectors = embeddings.get("vectors")
        if not isinstance(vectors, list) or len(vectors) != len(chunks):
            return failed(ctx, "validation.invalid_input", "one vector per chunk is required")
        for vector in vectors:
            if not isinstance(vector, list) or len(vector) != self._dimension or \
                    not all(_is_number(x) and math.isfinite(float(x)) for x in vector):
                return failed(ctx, "validation.invalid_input",
                              f"vector does not have the index dimension {self._dimension}")
        # One upsert covers one document version. The backend uses this to drop the other versions
        # of the document in the same step.
        document_ids = {c.get("document_id") for c in chunks if isinstance(c, Mapping)}
        versions = {c.get("version") for c in chunks if isinstance(c, Mapping)}
        if len(document_ids) != 1 or len(versions) != 1:
            return failed(ctx, "validation.invalid_input", "all chunks in one upsert must share a document and version")
        for chunk in chunks:
            if not isinstance(chunk, Mapping) or any(not isinstance(chunk.get(f), (str, int)) for f in CHUNK_FIELDS):
                return failed(ctx, "validation.invalid_input", "each chunk needs its K02 fields")
        return [list(map(float, v)) for v in vectors], model

    def _backend_failure(self, ctx, exc: Exception) -> dict:
        if isinstance(exc, BackendConflict):
            return failed(ctx, "resource.conflict", str(exc))
        if isinstance(exc, ContractError):
            return failed(ctx, exc.code, exc.error["message"])
        # Driver messages can carry connection details; only the exception type is reported.
        if _looks_unavailable(exc):
            return failed(ctx, "dependency.unavailable", "index store is unavailable")
        return failed(ctx, "internal.error", f"index operation failed ({type(exc).__name__})")


def _looks_unavailable(exc: Exception) -> bool:
    """True for driver errors that mean the store cannot be reached right now.

    Matched by class name, so this module does not need to import the driver.
    """
    return type(exc).__name__ in {"OperationalError", "PoolTimeout", "ConnectionTimeout"}


def _is_number(value: Any) -> bool:
    """True for an int or a float. ``bool`` is refused, although Python counts it as an int."""
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _hit(row: dict, score: float) -> dict:
    """Shape a stored row as one hit: the chunk, its score, and the evidence reference that K04 cites."""
    chunk = {field: row[field] for field in CHUNK_FIELDS}
    evidence = {"document_id": row["document_id"], "version": row["version"], "locator": row["locator"],
                "chunk_id": row["chunk_id"], "title": row["title"]}
    return {"chunk": chunk, "score": float(score), "evidence": evidence}


def service_from(config: Mapping[str, Any], ports: Mapping[str, Any], backend: Backend) -> IndexService:
    """Build the service for one provider. ``embedding_dimension`` is fixed for the index."""
    dimension = int(config.get("embedding_dimension", 256))
    if dimension < 1:
        raise ContractError("validation.invalid_input", "embedding_dimension must be at least 1")
    return IndexService(dimension, backend, ports.get("knowledge.embed"), ports.get("authz.policy"))
