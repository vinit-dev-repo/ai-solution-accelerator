"""K03: vector search (knowledge.search).

Providers (chosen in the solution manifest): ``default`` is pgvector through
C06 ``raw()`` (this entry point); ``memory`` is ``accel_k03.memory:create``.
Both satisfy ``accel_k03.ports.Index`` and ``Search`` and pass the same contract tests.
"""

from __future__ import annotations

from typing import Any, Mapping

from accel_contracts import ContractError

from .core import IndexService, service_from
from .pgvector import SCHEMA_PATTERN, PgBackend

__version__ = "0.1.0"


def create(config: Mapping[str, Any], ports: Mapping[str, Any]) -> IndexService:
    """Entrypoint for the ``default`` (pgvector) provider. The schema name is checked before any database access."""
    schema = config.get("schema", "public")
    if not isinstance(schema, str) or not SCHEMA_PATTERN.match(schema):
        raise ContractError("validation.invalid_input", "schema must be a lower-case SQL identifier")
    database = ports.get("persistence.sql")
    # The pool is fetched through raw() each time it is needed, not when the index is built.
    backend = PgBackend(lambda: database.raw() if database is not None else None,
                        schema, int(config.get("embedding_dimension", 256)))
    return service_from(config, ports, backend)


def health(module: IndexService) -> dict[str, str]:
    """Always reports ``ok`` for the default provider.

    It does not touch the database, so it says nothing about the database's state.
    """
    return {"status": "ok", "provider": "default"}
