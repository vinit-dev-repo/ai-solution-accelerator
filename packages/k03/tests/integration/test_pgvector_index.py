"""K03 integration tests: the same contract checks against pgvector (``default``).

Requires ``ACCEL_TEST_DATABASE_URL`` (PostgreSQL with the ``vector`` extension). Without it
the tests are skipped. Each test creates its own schema with a unique name and drops it
afterwards; nothing outside that schema is touched.

Assumption about C06: ``Database.raw()`` returns an open ``psycopg_pool.ConnectionPool``
whose connections are not autocommit, so K03 can use ``pool.connection()`` and
``conn.transaction()``. ``standin.StandInDatabase`` provides exactly that for these tests.
"""

import os
import uuid

import pytest
from psycopg import sql

from accel_k03 import create
from fakes import DEFAULT_DIMENSION, FakeEmbedder, FakePolicy, ctx, index_doc
from index_contract import CHECKS, POLICY_MODES, check_missing_policy_fails_closed
from standin import StandInDatabase

DSN = os.environ.get("ACCEL_TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not DSN, reason="ACCEL_TEST_DATABASE_URL is not set")

TASKS = {
    "check_best_match_first": "K03-01",
    "check_other_project_never_returned_even_as_best_match": "K03-04",
    "check_filter_applied_before_ranking": "K03-04",
    "check_deleted_document_not_returned": "K03-06",
    "check_replaced_version_not_returned": "K03-06",
    "check_delete_one_version_keeps_the_other": "K03-06",
    "check_wrong_dimension_rejected": "K03-01",
    "check_wrong_vector_length_rejected": "K03-01",
    "check_query_with_wrong_dimension_rejected": "K03-01",
    "check_other_model_rejected": "K03-01",
    "check_query_embeds_with_query_purpose": "K03-01",
    "check_scopes_are_required": "K03-04",
    "check_empty_index_returns_no_hits": "K03-01",
    "check_top_k_bounds_are_validated": "K03-01",
}


@pytest.fixture
def schema():
    """A unique schema for this test; dropped at the end, and nothing else is touched."""
    import psycopg

    name = f"k03_it_{uuid.uuid4().hex[:12]}"
    with psycopg.connect(DSN, autocommit=True) as conn:
        conn.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(name)))
    yield name
    with psycopg.connect(DSN, autocommit=True) as conn:
        conn.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(name)))


@pytest.fixture
def database():
    db = StandInDatabase(DSN)
    yield db
    db.close()


@pytest.fixture
def make(schema, database):
    """A factory of pgvector indexes in this test's schema."""

    def factory(*, dimension=DEFAULT_DIMENSION, policy="allow", embedder=None):
        ports = {"knowledge.embed": embedder or FakeEmbedder(dimension),
                 "persistence.sql": database}
        if policy == "allow":
            ports["authz.policy"] = FakePolicy("allow")
        elif policy is not None:
            ports["authz.policy"] = policy
        return create({"schema": schema, "embedding_dimension": dimension}, ports)

    return factory


@pytest.mark.parametrize("check", [pytest.param(c, id=c.__name__) for c in CHECKS])
def test_pgvector_contract(check, make):
    check(make)


@pytest.mark.parametrize("mode", POLICY_MODES)
def test_pgvector_missing_policy_fails_closed(mode, make):
    check_missing_policy_fails_closed(make, mode)


def test_dimension_is_recorded_and_a_different_configuration_is_refused(schema, database):
    first = create({"schema": schema, "embedding_dimension": 8},
                   {"knowledge.embed": FakeEmbedder(8), "authz.policy": FakePolicy(), "persistence.sql": database})
    assert index_doc(first, ctx(), "doc-a", 1, ["refund policy"], embedder=FakeEmbedder(8))["status"] == "success"
    second = create({"schema": schema, "embedding_dimension": 16},
                    {"knowledge.embed": FakeEmbedder(16), "authz.policy": FakePolicy(), "persistence.sql": database})
    result = second.query(ctx(), {"text": "refund", "top_k": 1})
    assert result["error"]["code"] == "resource.conflict"


def test_migration_is_recorded_once_and_rerun_is_idempotent(schema, make):
    first = make(dimension=8, embedder=FakeEmbedder(8))
    assert index_doc(first, ctx(), "doc-a", 1, ["refund policy"], embedder=FakeEmbedder(8))["status"] == "success"
    again = make(dimension=8, embedder=FakeEmbedder(8))
    assert index_doc(again, ctx(), "doc-b", 1, ["parking"], embedder=FakeEmbedder(8))["status"] == "success"
    rows = database_rows(DSN, schema, "SELECT version FROM k03_migrations")
    assert rows == [(1,)]


def test_chunk_rows_record_model_name_version_and_dimension(schema, make):
    svc = make(dimension=8, embedder=FakeEmbedder(8, name="model-x", version="7"))
    index_doc(svc, ctx(), "doc-a", 1, ["refund policy"], embedder=FakeEmbedder(8, name="model-x", version="7"))
    rows = database_rows(DSN, schema, "SELECT model_name, model_version, dimension FROM k03_chunks")
    assert rows == [("model-x", "7", 8)]


def database_rows(dsn, schema, query):
    import psycopg

    with psycopg.connect(dsn, autocommit=True) as conn:
        conn.execute(sql.SQL("SET search_path TO {}, public").format(sql.Identifier(schema)))
        return conn.execute(query).fetchall()
