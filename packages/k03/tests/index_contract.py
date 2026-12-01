"""Contract checks that every K03 provider must pass.

Each check takes ``make(dimension=..., policy=..., embedder=...)`` and returns a
service bound to a fresh, empty index. ``tests/contract`` runs them against
``memory``; ``tests/integration`` runs the same checks against ``default``.
"""

from __future__ import annotations

import pytest

from fakes import DEFAULT_DIMENSION, FakeEmbedder, FakePolicy, ctx, index_doc

ACME = ctx("acme")
GLOBEX = ctx("globex")


def _query(service, text: str, top_k: int = 5, who: dict = ACME):
    return service.query(who, {"text": text, "top_k": top_k})


def check_best_match_first(make):
    svc = make()
    index_doc(svc, ACME, "doc-a", 1, ["refund policy thirty days", "parking permits"])
    result = _query(svc, "refund policy thirty days", top_k=2)
    assert result["status"] == "success"
    hits = result["data"]
    assert hits[0]["chunk"]["document_id"] == "doc-a"
    assert hits[0]["score"] >= hits[1]["score"]
    assert hits[0]["evidence"] == {"document_id": "doc-a", "version": 1, "locator": "p1",
                                   "chunk_id": "doc-a:1:p1:0", "title": "Policy"}


def check_other_project_never_returned_even_as_best_match(make):
    svc = make()
    index_doc(svc, GLOBEX, "globex-doc", 1, ["refund policy thirty days"])
    index_doc(svc, ACME, "acme-doc", 1, ["parking permits only"])
    hits = _query(svc, "refund policy thirty days").get("data")
    assert hits is not None
    assert all(h["chunk"]["document_id"] != "globex-doc" for h in hits), "another project's chunk leaked"


def check_filter_applied_before_ranking(make):
    svc = make()
    index_doc(svc, GLOBEX, "globex-doc", 1, ["refund policy thirty days"])
    index_doc(svc, ACME, "acme-doc", 1, ["refund"])
    result = _query(svc, "refund policy thirty days", top_k=1)
    assert result["status"] == "success"
    assert [h["chunk"]["document_id"] for h in result["data"]] == ["acme-doc"], \
        "the filter must run before the top-k cut, not after it"


@pytest.mark.parametrize("mode", ["missing", "none", "other", "empty"])
def check_missing_policy_fails_closed(make, mode):
    policy = None if mode == "missing" else FakePolicy(mode)
    svc = make(policy=policy)
    index_doc(svc, ACME, "acme-doc", 1, ["refund policy"])
    result = _query(svc, "refund policy")
    assert result["status"] == "failed"
    assert result["error"]["code"] == "policy.blocked"
    assert "data" not in result


def check_deleted_document_not_returned(make):
    svc = make()
    index_doc(svc, ACME, "doc-a", 1, ["refund policy thirty days"])
    index_doc(svc, ACME, "doc-b", 1, ["refund policy fourteen days"])
    deleted = svc.delete(ACME, "doc-a")
    assert deleted["status"] == "success" and deleted["data"] == 1
    documents = {h["chunk"]["document_id"] for h in _query(svc, "refund policy days").get("data", [])}
    assert documents == {"doc-b"}


def check_replaced_version_not_returned(make):
    svc = make()
    index_doc(svc, ACME, "doc-a", 1, ["refund policy thirty days"])
    index_doc(svc, ACME, "doc-a", 2, ["refund policy fourteen days"])
    hits = _query(svc, "refund policy thirty days").get("data", [])
    assert {h["evidence"]["version"] for h in hits} == {2}, "the old version must not be retrievable"


def check_delete_one_version_keeps_the_other(make):
    svc = make()
    index_doc(svc, ACME, "doc-a", 1, ["alpha beta"])
    index_doc(svc, ACME, "doc-a", 2, ["gamma delta"])
    # The upsert of version 2 already removed version 1, so deleting version 1 removes nothing.
    assert svc.delete(ACME, "doc-a", 1)["data"] == 0
    assert svc.delete(ACME, "doc-a", 2)["data"] == 1
    assert _query(svc, "gamma delta").get("data") == []


def check_wrong_dimension_rejected(make):
    svc = make(dimension=DEFAULT_DIMENSION)
    wrong = FakeEmbedder(dimension=DEFAULT_DIMENSION // 2)
    result = index_doc(svc, ACME, "doc-a", 1, ["refund policy"], embedder=wrong)
    assert result["status"] == "failed"
    assert result["error"]["code"] == "validation.invalid_input"
    assert _query(svc, "refund policy").get("data") == [], "nothing was written"


def check_wrong_vector_length_rejected(make):
    svc = make(dimension=DEFAULT_DIMENSION)
    from fakes import chunks_for
    embeddings = {"model": FakeEmbedder(DEFAULT_DIMENSION).model(), "vectors": [[1.0, 0.0]]}
    result = svc.upsert(ACME, chunks_for("doc-a", 1, ["refund policy"]), embeddings)
    assert result["error"]["code"] == "validation.invalid_input"


def check_query_with_wrong_dimension_rejected(make):
    # The query embedder yields half the index dimension; refused before any row is read.
    svc = make(dimension=DEFAULT_DIMENSION, embedder=FakeEmbedder(DEFAULT_DIMENSION // 2))
    result = svc.query(ACME, {"text": "refund policy", "top_k": 1})
    assert result["status"] == "failed"
    assert result["error"]["code"] == "validation.invalid_input"


def check_other_model_rejected(make):
    svc = make()
    index_doc(svc, ACME, "doc-a", 1, ["refund policy"], embedder=FakeEmbedder(name="model-a"))
    other = index_doc(svc, ACME, "doc-b", 1, ["parking"], embedder=FakeEmbedder(name="model-b"))
    assert other["status"] == "failed" and other["error"]["code"] == "resource.conflict"
    query = make(embedder=FakeEmbedder(name="model-b"))
    index_doc(query, ACME, "doc-a", 1, ["refund policy"], embedder=FakeEmbedder(name="model-a"))
    result = query.query(ACME, {"text": "refund policy", "top_k": 1})
    assert result["error"]["code"] == "resource.conflict"


def check_query_embeds_with_query_purpose(make):
    embedder = FakeEmbedder()
    svc = make(embedder=embedder)
    index_doc(svc, ACME, "doc-a", 1, ["refund policy"], embedder=embedder)
    _query(svc, "refund policy")
    assert embedder.purposes[-1] == "query"


def check_scopes_are_required(make):
    svc = make()
    index_doc(svc, ACME, "doc-a", 1, ["refund policy"])
    assert _query_no_read(svc)["error"]["code"] == "auth.forbidden"
    result = svc.upsert(ctx("acme", scopes=["knowledge:read"]), [], {})
    assert result["error"]["code"] == "auth.forbidden"


def _query_no_read(svc):
    return svc.query(ctx("acme", scopes=["knowledge:write"]), {"text": "refund", "top_k": 1})


def check_empty_index_returns_no_hits(make):
    svc = make()
    result = _query(svc, "refund policy")
    assert result == {"status": "success", "trace_id": "trace-0001", "data": []}


def check_top_k_bounds_are_validated(make):
    svc = make()
    assert _query(svc, "refund", top_k=0)["error"]["code"] == "validation.invalid_input"
    assert _query(svc, "refund", top_k=101)["error"]["code"] == "validation.invalid_input"


CHECKS = [
    check_best_match_first,
    check_other_project_never_returned_even_as_best_match,
    check_filter_applied_before_ranking,
    check_deleted_document_not_returned,
    check_replaced_version_not_returned,
    check_delete_one_version_keeps_the_other,
    check_wrong_dimension_rejected,
    check_wrong_vector_length_rejected,
    check_query_with_wrong_dimension_rejected,
    check_other_model_rejected,
    check_query_embeds_with_query_purpose,
    check_scopes_are_required,
    check_empty_index_returns_no_hits,
    check_top_k_bounds_are_validated,
]


POLICY_MODES = ["missing", "none", "other", "empty"]
