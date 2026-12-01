"""C04 security tests (offline): delegation, hostile input and what a denial reveals."""

import json

import pytest
from accel_contracts import ContractError
from accel_contracts.context import derive_child_context

from accel_c04.policy import Authorizer
from c04_support import make_ctx, resource


def test_a_delegated_child_cannot_gain_a_scope_its_parent_lacks():
    policy = Authorizer()
    parent = make_ctx(scopes=("knowledge:read",))
    with pytest.raises(ContractError) as escalation:
        derive_child_context(parent, "req-child-1", {"scopes": ["knowledge:read", "knowledge:write"]})
    assert escalation.value.code == "auth.forbidden"

    narrowed = derive_child_context(parent, "req-child-2", {"scopes": ["knowledge:read"]})
    assert policy.authorize(narrowed, "document.read", resource("document"))["status"] == "success"
    assert policy.authorize(narrowed, "document.ingest", resource("document"))["status"] == "failed"


def test_a_child_context_keeps_its_parents_project_and_cannot_change_it():
    parent = make_ctx("acme", scopes=("knowledge:read",))
    child = derive_child_context(parent, "req-child-3")
    assert child["project_id"] == "acme"
    with pytest.raises(ContractError):
        derive_child_context(parent, "req-child-4", {"project_id": "globex"})


def test_scopes_are_matched_exactly_with_no_wildcards():
    policy = Authorizer()
    for scope in ("knowledge:*", "knowledge:", "*", "knowledge:write:extra"):
        ctx = make_ctx(scopes=(scope,))
        assert policy.authorize(ctx, "document.ingest", resource("document"))["status"] == "failed"
        assert policy.authorize(ctx, "document.read", resource("document"))["status"] == "failed"


def test_a_denial_never_names_the_other_project():
    policy = Authorizer()
    result = policy.authorize(make_ctx("acme"), "document.read", resource("document", project="secret-globex-9"))
    assert result["status"] == "failed"
    assert "secret-globex-9" not in json.dumps(result)


def test_hostile_action_and_resource_values_are_denied_not_raised():
    policy = Authorizer()
    ctx = make_ctx()
    hostile_actions = ["document.read; DROP TABLE x", "../../etc/passwd", 42, None, ["document.read"]]
    for action in hostile_actions:
        assert policy.authorize(ctx, action, resource("document"))["status"] == "failed"
    hostile_resources = [
        {"type": "document"},
        {"type": "document", "project_id": "acme", "id": "bad id with spaces"},
        {"type": ["document"], "project_id": "acme"},
        "document",
    ]
    for ref in hostile_resources:
        result = policy.authorize(ctx, "document.read", ref)
        assert result["status"] == "failed"
        assert result["error"]["code"] == "validation.invalid_input"


def test_scope_filter_refuses_unknown_resource_types_for_callers_to_fail_closed():
    policy = Authorizer()
    with pytest.raises(ContractError):
        policy.scope_filter(make_ctx(), "document; DROP")
