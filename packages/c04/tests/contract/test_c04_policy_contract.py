"""C04 contract tests: the authorization decisions the slice depends on."""

import pytest
from accel_contracts import ContractError, assert_valid

from accel_c04 import create, health
from accel_c04.matrix import MATRIX, Rule
from accel_c04.policy import Authorizer
from c04_support import make_ctx, resource


def _denied(result, code="auth.forbidden"):
    assert result["status"] == "failed", result
    assert result["error"]["code"] == code, result
    assert_valid("result", result)


def _allowed(result):
    assert result["status"] == "success", result
    assert_valid("result", result)
    return result["data"]


@pytest.mark.task("C04-01")
def test_default_deny_for_unknown_actions_resources_and_contexts():
    policy = Authorizer()
    everything = make_ctx(scopes=("knowledge:read", "knowledge:write"))
    _denied(policy.authorize(everything, "document.purge", resource("document")))
    _denied(policy.authorize(everything, "", resource("document")))
    _denied(policy.authorize(everything, "document.read", resource("ticket")))
    _denied(policy.authorize(make_ctx(scopes=()), "document.read", resource("document")))
    _denied(policy.authorize({"trace_id": "trace-0001", "scopes": ["knowledge:read"]},
                             "document.read", resource("document")), code="auth.unauthenticated")
    _denied(policy.authorize(everything, "document.read", "acme"), code="validation.invalid_input")


@pytest.mark.task("C04-01")
def test_least_privilege_read_only_context_cannot_ingest_or_delete():
    policy = Authorizer()
    reader = make_ctx(scopes=("knowledge:read",))
    assert _allowed(policy.authorize(reader, "document.read", resource("document")))["allowed"] is True
    assert _allowed(policy.authorize(reader, "conversation.send", resource("conversation")))["allowed"]
    _denied(policy.authorize(reader, "document.ingest", resource("document")))
    _denied(policy.authorize(reader, "document.delete", resource("document")))


@pytest.mark.task("C04-01")
def test_writer_without_read_cannot_read():
    policy = Authorizer()
    writer = make_ctx(scopes=("knowledge:write",))
    _allowed(policy.authorize(writer, "document.ingest", resource("document")))
    _denied(policy.authorize(writer, "document.read", resource("document")))


@pytest.mark.task("C04-01")
def test_matrix_is_validated_when_the_module_starts():
    assert len(MATRIX) == 5
    with pytest.raises(ContractError):
        Authorizer(rules=[])
    with pytest.raises(ContractError):
        Authorizer(rules=[Rule("document.read", "document", "knowledge:read"),
                          Rule("document.read", "document", "knowledge:write")])
    with pytest.raises(ContractError):
        Authorizer(rules=[Rule("Document Read", "document", "knowledge:read")])
    with pytest.raises(ContractError):
        Authorizer(rules=[Rule("document.read", "document", "Knowledge Read")])
    with pytest.raises(ContractError):
        Authorizer(rules=[Rule("x", "document", "knowledge:read")])


@pytest.mark.task("C04-03")
def test_cross_project_reads_and_writes_are_denied_whatever_the_scopes():
    policy = Authorizer()
    powerful = make_ctx("acme", scopes=("knowledge:read", "knowledge:write"))
    _denied(policy.authorize(powerful, "document.read", resource("document", project="globex")))
    _denied(policy.authorize(powerful, "document.ingest", resource("document", project="globex")))
    _denied(policy.authorize(powerful, "document.delete", resource("document", project="globex")))
    _denied(policy.authorize(powerful, "conversation.send", resource("conversation", project="globex")))
    _allowed(policy.authorize(powerful, "document.read", resource("document", project="acme")))


@pytest.mark.task("C04-03")
def test_scope_filter_always_returns_the_contexts_own_project():
    policy = Authorizer()
    for scopes in ((), ("knowledge:read",), ("knowledge:read", "knowledge:write")):
        for project in ("acme", "globex"):
            ctx = make_ctx(project, scopes=scopes)
            assert policy.scope_filter(ctx, "document") == {"project_id": project}
    with pytest.raises(ContractError):
        policy.scope_filter(make_ctx(), "ticket")
    with pytest.raises(ContractError):
        policy.scope_filter({"trace_id": "trace-0001", "scopes": []}, "document")


@pytest.mark.task("C04-03")
def test_health_reports_ok_for_the_built_policy():
    assert health(create({}, {})) == {"status": "ok"}
