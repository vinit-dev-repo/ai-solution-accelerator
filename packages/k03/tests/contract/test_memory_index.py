"""K03 contract tests against the ``memory`` provider (offline).

The same checks run against ``default`` (pgvector) in tests/integration.
"""

import pytest

from accel_k03.memory import create as create_memory
from fakes import DEFAULT_DIMENSION, FakeEmbedder, FakePolicy
from index_contract import CHECKS, POLICY_MODES, check_missing_policy_fails_closed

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
def make():
    """A factory of fresh memory indexes. ``policy=None`` leaves the policy port unbound."""

    def factory(*, dimension=DEFAULT_DIMENSION, policy="allow", embedder=None):
        ports = {"knowledge.embed": embedder or FakeEmbedder(dimension),
                 "persistence.sql": object()}  # bound, unused by the memory provider
        if policy == "allow":
            ports["authz.policy"] = FakePolicy("allow")
        elif policy is not None:
            ports["authz.policy"] = policy
        return create_memory({"embedding_dimension": dimension}, ports)

    return factory


@pytest.mark.parametrize(
    "check",
    [pytest.param(c, id=c.__name__, marks=pytest.mark.task(TASKS[c.__name__])) for c in CHECKS],
)
def test_memory_contract(check, make):
    check(make)


@pytest.mark.parametrize(
    "mode",
    [pytest.param(m, id=f"policy-{m}", marks=pytest.mark.task("K03-04")) for m in POLICY_MODES],
)
def test_memory_missing_policy_fails_closed(mode, make):
    check_missing_policy_fails_closed(make, mode)
