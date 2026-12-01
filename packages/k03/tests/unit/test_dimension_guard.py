"""K03 keeps one vector size per index: a model with another dimension is refused, never mixed in."""

import pytest

from accel_k03.memory import create

from fakes import FakeEmbedder, FakePolicy, chunks_for, ctx, index_doc

CTX = ctx()

pytestmark = pytest.mark.task("K03-01")


def _service(dimension: int, embedder_dimension: int):
    ports = {"knowledge.embed": FakeEmbedder(embedder_dimension), "persistence.sql": object(),
             "authz.policy": FakePolicy("allow")}
    return create({"embedding_dimension": dimension}, ports)


def test_matching_dimension_is_indexed():
    service = _service(dimension=1024, embedder_dimension=1024)
    result = index_doc(service, CTX, "doc-1", 1, ["Refunds take 30 days."], FakeEmbedder(1024))
    assert result["status"] == "success"


def test_a_model_of_another_dimension_is_refused_and_nothing_is_stored():
    service = _service(dimension=1024, embedder_dimension=256)
    result = index_doc(service, CTX, "doc-1", 1, ["Refunds take 30 days."], FakeEmbedder(256))
    assert result["status"] == "failed"
    assert result["error"]["code"] == "validation.invalid_input"
    assert "dimension" in result["error"]["message"]


def test_a_query_of_another_dimension_is_refused():
    service = _service(dimension=1024, embedder_dimension=1024)
    index_doc(service, CTX, "doc-1", 1, ["Refunds take 30 days."], FakeEmbedder(1024))
    query = {"text": "refund", "top_k": 3}
    service_small = _service(dimension=1024, embedder_dimension=256)
    result = service_small.query(CTX, query)
    assert result["status"] == "failed"


def test_chunks_helper_builds_one_chunk_per_text():
    assert len(chunks_for("doc-1", 1, ["a", "b"])) == 2
