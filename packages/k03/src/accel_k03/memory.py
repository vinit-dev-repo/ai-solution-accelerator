"""``memory`` provider: exact cosine search held in this process.

Used by the offline tiers and the offline demo. Same contract as ``default``
(see ``core.py``); the project filter is applied before ranking and the top-k
cut is taken after it.
"""

from __future__ import annotations

import math
from typing import Any, Mapping

from .core import CHUNK_FIELDS, BackendConflict, IndexService, service_from


def _cosine(a: list[float], b: list[float]) -> float:
    """Cosine similarity. A zero vector gives 0.0, so there is no division by zero."""
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    return dot / (na * nb) if na and nb else 0.0


class MemoryBackend:
    """Chunk rows held in a dict for this process only. Nothing is written to disk, so a restart empties the index."""

    def __init__(self) -> None:
        self._rows: dict[tuple[str, str], dict[str, Any]] = {}
        self._model: dict | None = None

    def index_model(self, ctx) -> dict | None:
        """The model of the first upsert, or None when nothing has been stored."""
        return dict(self._model) if self._model else None

    def upsert(self, ctx, project_id, chunks, vectors, model) -> int:
        """Store rows keyed by project and chunk id. The first model stored becomes the index model."""
        if self._model is None:
            self._model = dict(model)
        elif (self._model["name"], self._model["version"]) != (model["name"], model["version"]):
            raise BackendConflict("the index holds embeddings from another model; reindex first")
        document_id = chunks[0]["document_id"]
        version = chunks[0]["version"]
        # One live version per document: rows of other versions go in the same step.
        for key in [k for k, r in self._rows.items()
                    if k[0] == project_id and r["document_id"] == document_id and r["version"] != version]:
            del self._rows[key]
        for chunk, vector in zip(chunks, vectors):
            row = {field: chunk[field] for field in CHUNK_FIELDS}
            row.update(vector=list(vector), model_name=model["name"], model_version=model["version"],
                       dimension=model["dimension"])
            self._rows[(project_id, chunk["chunk_id"])] = row
        return len(chunks)

    def delete(self, ctx, project_id, document_id, version) -> int:
        """Remove the rows of one document in one project, or of one version. Returns the count removed."""
        keys = [k for k, r in self._rows.items()
                if k[0] == project_id and r["document_id"] == document_id
                and (version is None or r["version"] == version)]
        for key in keys:
            del self._rows[key]
        return len(keys)

    def search(self, ctx, project_id, vector, top_k, min_score) -> list[tuple[dict, float]]:
        """Score this project's rows against ``vector`` and return the best ``top_k`` at or above ``min_score``."""
        if self._model is None:
            return []
        scored = []
        for (project, _chunk_id), row in self._rows.items():
            if project != project_id:
                continue  # another project's chunk is never scored
            # A row stored under another model is skipped, since its vector is not comparable with this query.
            if (row["model_name"], row["model_version"]) != (self._model["name"], self._model["version"]):
                continue
            score = _cosine(vector, row["vector"])
            if score >= min_score:
                scored.append((row, score))
        # Ties on score are broken by chunk id, so the same index always returns the same order.
        scored.sort(key=lambda item: (-item[1], item[0]["chunk_id"]))
        return [({field: row[field] for field in CHUNK_FIELDS}, score) for row, score in scored[:top_k]]


def create(config: Mapping[str, Any], ports: Mapping[str, Any]) -> IndexService:
    """Entrypoint for the ``memory`` provider. Uses the same service checks as ``default``."""
    return service_from(config, ports, MemoryBackend())


def health(module: Any) -> dict[str, str]:
    """Always reports ``ok`` for the memory provider."""
    return {"status": "ok", "provider": "memory"}
