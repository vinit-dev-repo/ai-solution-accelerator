"""``default`` provider: pgvector on PostgreSQL, reached through C06 ``raw()``.

K03 owns its tables in one schema (config ``schema``, default ``public``):

* ``k03_migrations`` records applied K03 migrations (version 1 creates the rest);
* ``k03_index`` holds the single index row: dimension and embedding model;
* ``k03_chunks`` holds one row per chunk with ``vector(<dimension>)``, the
  model name, version and dimension, and the K02 fields.

Every statement runs in a transaction with ``SET LOCAL search_path`` to that
schema (then ``public``, where the ``vector`` type lives). The project filter
sits in the ``WHERE`` clause of the same statement that orders by cosine
distance, so another project's chunk can never take a place in the top-k.
Vectors are sent as text literals cast to ``vector``.
"""

from __future__ import annotations

import re
import threading
from contextlib import contextmanager
from typing import Any, Callable, Iterator

from accel_contracts import ContractError
from psycopg import sql

from .core import BackendConflict, CHUNK_FIELDS

# The schema name is used inside SQL, so only plain lower-case names pass. The check runs before any database access.
SCHEMA_PATTERN = re.compile(r"^[a-z_][a-z0-9_]{0,62}$")


def _vector_literal(vector: list[float]) -> str:
    """A vector as pgvector text, such as ``[0.1,0.2]``. ``repr`` keeps every digit of each float."""
    return "[" + ",".join(repr(float(x)) for x in vector) + "]"


class PgBackend:
    """The ``Backend`` for the default provider: tables in one schema, reached through the C06 connection pool."""

    def __init__(self, pool_getter: Callable[[], Any], schema: str, dimension: int) -> None:
        if not SCHEMA_PATTERN.match(schema):
            raise ContractError("validation.invalid_input", "schema must be a lower-case SQL identifier")
        self._pool_getter = pool_getter
        self._schema = schema
        self._dimension = dimension
        self._ready = False
        self._lock = threading.Lock()

    # --- connections ---------------------------------------------------------

    def _pool(self) -> Any:
        """The connection pool from C06. ``dependency.unavailable`` when no SQL store is bound."""
        pool = self._pool_getter()
        if pool is None:
            raise ContractError("dependency.unavailable", "persistence.sql is not bound to K03")
        return pool

    @contextmanager
    def _tx(self) -> Iterator[Any]:
        """A connection inside one transaction, with the schema on the search path.

        The transaction commits on success and rolls back on error.
        """
        with self._pool().connection() as conn:
            with conn.transaction():
                # SET LOCAL lasts only until this transaction ends. The schema is not left set
                # on a pooled connection.
                conn.execute(sql.SQL("SET LOCAL search_path TO {}, public").format(sql.Identifier(self._schema)))
                yield conn

    def _ensure(self) -> None:
        """Create the schema and tables once; check the stored dimension. Idempotent."""
        if self._ready:
            return
        # Two threads can both see "not ready"; the lock lets only one of them run the setup.
        with self._lock:
            if self._ready:
                return
            pool = self._pool()
            with pool.connection() as conn:
                with conn.transaction():
                    conn.execute(sql.SQL("CREATE SCHEMA IF NOT EXISTS {}").format(sql.Identifier(self._schema)))
                    conn.execute(sql.SQL("SET LOCAL search_path TO {}, public").format(sql.Identifier(self._schema)))
                    conn.execute("CREATE TABLE IF NOT EXISTS k03_migrations "
                                 "(version integer PRIMARY KEY, name text NOT NULL, "
                                 "applied_at timestamptz NOT NULL DEFAULT now())")
                    applied = {row[0] for row in conn.execute("SELECT version FROM k03_migrations").fetchall()}
                    if 1 not in applied:
                        conn.execute(
                            "CREATE TABLE IF NOT EXISTS k03_index ("
                            " id smallint PRIMARY KEY CHECK (id = 1),"
                            " dimension integer NOT NULL,"
                            " model_name text NOT NULL,"
                            " model_version text NOT NULL)")
                        conn.execute(
                                     "CREATE TABLE IF NOT EXISTS k03_chunks ("
                                     " project_id text NOT NULL,"
                                     " chunk_id text NOT NULL,"
                                     " document_id text NOT NULL,"
                                     " version integer NOT NULL,"
                                     " locator text NOT NULL,"
                                     " heading text NOT NULL,"
                                     " title text NOT NULL,"
                                     " text text NOT NULL,"
                                     " content_hash text NOT NULL,"
                                     " model_name text NOT NULL,"
                                     " model_version text NOT NULL,"
                                     " dimension integer NOT NULL,"
                                     f" embedding vector({int(self._dimension)}) NOT NULL,"
                                     " PRIMARY KEY (project_id, chunk_id))")
                        conn.execute("INSERT INTO k03_migrations (version, name) VALUES (1, 'k03_tables')")
                    # The vector column has a fixed size, so a stored dimension that differs from the config is refused.
                    row = conn.execute("SELECT dimension FROM k03_index WHERE id = 1").fetchone()
                    if row is not None and row[0] != self._dimension:
                        raise BackendConflict(
                            f"the index was created with dimension {row[0]}; the configuration says {self._dimension}")
            self._ready = True

    # --- Backend ---------------------------------------------------------------

    def index_model(self, ctx) -> dict | None:
        """The model stored in the index row, or None when the index is empty."""
        self._ensure()
        with self._tx() as conn:
            row = conn.execute("SELECT model_name, model_version, dimension FROM k03_index WHERE id = 1").fetchone()
        if row is None:
            return None
        return {"name": row[0], "version": row[1], "dimension": row[2]}

    def upsert(self, ctx, project_id, chunks, vectors, model) -> int:
        """Write the chunks in one transaction. Returns the number of chunks written."""
        self._ensure()
        document_id = chunks[0]["document_id"]
        version = chunks[0]["version"]
        with self._tx() as conn:
            row = conn.execute("SELECT model_name, model_version FROM k03_index WHERE id = 1").fetchone()
            # The first write records the model. Later writes must use the same one.
            if row is None:
                conn.execute("INSERT INTO k03_index (id, dimension, model_name, model_version) VALUES (1, %s, %s, %s)",
                             (model["dimension"], model["name"], model["version"]))
            # Vectors from a different model would make the index inconsistent, so the write is refused.
            elif tuple(row) != (model["name"], model["version"]):
                raise BackendConflict("the index holds embeddings from another model; reindex first")
            # One live version per document: rows of other versions go in the same transaction.
            conn.execute("DELETE FROM k03_chunks WHERE project_id = %s AND document_id = %s AND version <> %s",
                         (project_id, document_id, version))
            # The upsert on (project, chunk id) means a retried ingest replaces its rows instead of duplicating them.
            for chunk, vector in zip(chunks, vectors):
                conn.execute(
                    "INSERT INTO k03_chunks (project_id, chunk_id, document_id, version, locator, heading, title,"
                    " text, content_hash, model_name, model_version, dimension, embedding)"
                    " VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s::vector)"
                    " ON CONFLICT (project_id, chunk_id) DO UPDATE SET"
                    " document_id = EXCLUDED.document_id, version = EXCLUDED.version,"
                    " locator = EXCLUDED.locator, heading = EXCLUDED.heading, title = EXCLUDED.title,"
                    " text = EXCLUDED.text, content_hash = EXCLUDED.content_hash,"
                    " model_name = EXCLUDED.model_name, model_version = EXCLUDED.model_version,"
                    " dimension = EXCLUDED.dimension, embedding = EXCLUDED.embedding",
                    (project_id, chunk["chunk_id"], chunk["document_id"], chunk["version"], chunk["locator"],
                     chunk["heading"], chunk["title"], chunk["text"], chunk["content_hash"],
                     model["name"], model["version"], model["dimension"], _vector_literal(vector)))
        return len(chunks)

    def delete(self, ctx, project_id, document_id, version) -> int:
        """Delete the rows of one document in one project, or of one version. Returns the rows removed."""
        self._ensure()
        with self._tx() as conn:
            if version is None:
                cursor = conn.execute("DELETE FROM k03_chunks WHERE project_id = %s AND document_id = %s",
                                      (project_id, document_id))
            else:
                cursor = conn.execute(
                    "DELETE FROM k03_chunks WHERE project_id = %s AND document_id = %s AND version = %s",
                    (project_id, document_id, version))
            return cursor.rowcount

    def search(self, ctx, project_id, vector, top_k, min_score) -> list[tuple[dict, float]]:
        """Run one ranked query. The project and model filters are in the same statement as the ORDER BY."""
        self._ensure()
        literal = _vector_literal(vector)
        with self._tx() as conn:
            index = conn.execute("SELECT model_name, model_version FROM k03_index WHERE id = 1").fetchone()
            # An empty index has nothing to rank.
            if index is None:
                return []
            rows = conn.execute(
                "SELECT " + ", ".join(CHUNK_FIELDS) + ", 1 - (embedding <=> %s::vector) AS score"
                " FROM k03_chunks"
                " WHERE project_id = %s AND model_name = %s AND model_version = %s"
                "   AND 1 - (embedding <=> %s::vector) >= %s"
                " ORDER BY embedding <=> %s::vector, chunk_id"
                " LIMIT %s",
                (literal, project_id, index[0], index[1], literal, min_score, literal, top_k)).fetchall()
        return [({field: value for field, value in zip(CHUNK_FIELDS, row[:-1])}, float(row[-1])) for row in rows]
