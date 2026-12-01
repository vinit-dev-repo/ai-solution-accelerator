"""C04 ``authz.policy``: default-deny authorization against the permission matrix.

Decision order for ``authorize``:

1. the context is a valid ExecutionContext, otherwise ``auth.unauthenticated``;
2. the action is in the matrix, otherwise ``auth.forbidden`` (default deny);
3. the resource is well formed (``validation.invalid_input`` otherwise) and of the type the action needs;
4. the resource belongs to the caller's project, whatever scopes the caller holds;
5. the caller holds the scope the matrix requires for the action (exact match; no wildcards).

Denials are ``failed`` results. Reasons name the rule that failed and never echo another
project's identifier.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from accel_contracts import ContractError, is_valid, is_valid_id
from accel_contracts.types import ExecutionContext, Result

from .matrix import MATRIX, Rule, validate_matrix
from .ports import PolicyDecision, ResourceRef, ScopeFilter


def _trace(ctx: object) -> str:
    """Trace id to echo in the result. A malformed context may carry a bad one, so a fixed value is used then."""
    if isinstance(ctx, Mapping) and is_valid_id(ctx.get("trace_id")):
        return str(ctx["trace_id"])
    return "c04-untraced"


def _context(ctx: object) -> ExecutionContext:
    if not is_valid("execution-context", ctx):
        raise ContractError("auth.unauthenticated", "no valid execution context")
    return ctx  # type: ignore[return-value]


def _resource(resource: object) -> dict[str, Any]:
    if not isinstance(resource, Mapping):
        raise ContractError("validation.invalid_input", "resource must be an object")
    resource_type = resource.get("type")
    project_id = resource.get("project_id")
    if not isinstance(resource_type, str) or not isinstance(project_id, str) or not is_valid_id(project_id):
        raise ContractError("validation.invalid_input", "resource needs a type and a valid project_id")
    checked: dict[str, Any] = {"type": resource_type, "project_id": project_id}
    if "id" in resource and not is_valid_id(resource["id"]):
        raise ContractError("validation.invalid_input", "resource id is not a valid identifier")
    return checked


class Authorizer:
    """Provider ``default``: implements ``accel_c04.ports.Policy`` from the permission matrix."""

    def __init__(self, rules: Sequence[Rule] = MATRIX) -> None:
        validate_matrix(rules)
        self._rules = {rule.action: rule for rule in rules}
        self._resource_types = frozenset(rule.resource_type for rule in rules)

    def authorize(self, ctx: ExecutionContext, action: str, resource: ResourceRef) -> Result:
        """Decide whether ``ctx`` may perform ``action`` on ``resource``. Follows the order in the module docstring.

        Returns ``success`` with a ``PolicyDecision``, or ``failed`` with the error code of the first rule that
        denies. Never raises for a denial.
        """
        trace = _trace(ctx)
        # Every denial is raised as a ContractError inside this try and returned as a failed Result.
        # Other exceptions are not caught here.
        try:
            context = _context(ctx)
            rule = self._rules.get(action) if isinstance(action, str) else None
            if rule is None:
                raise ContractError("auth.forbidden", "the action is not in the permission matrix")
            target = _resource(resource)
            if target["type"] != rule.resource_type:
                raise ContractError("auth.forbidden",
                                    f"{action} applies to {rule.resource_type} resources only")
            if target["project_id"] != context["project_id"]:
                raise ContractError("auth.forbidden", "the resource is outside the caller's project")
            if rule.scope not in context["scopes"]:
                raise ContractError("auth.forbidden", f"the scope {rule.scope} is required for {action}")
            decision: PolicyDecision = {
                "allowed": True,
                "action": action,
                "resource_type": rule.resource_type,
                "project_id": context["project_id"],
                "required_scope": rule.scope,
            }
            return {"status": "success", "trace_id": trace, "data": decision}  # type: ignore[return-value]
        except ContractError as exc:
            return {"status": "failed", "trace_id": trace, "error": exc.error}  # type: ignore[return-value]

    def scope_filter(self, ctx: ExecutionContext, resource_type: str) -> ScopeFilter:
        """Project filter for a search or listing. Raises ``ContractError`` instead of returning a failed Result."""
        # Unlike authorize, this raises: the port requires callers to fail closed when it cannot filter.
        context = _context(ctx)
        if resource_type not in self._resource_types:
            raise ContractError("validation.invalid_input", "resource type is not in the permission matrix")
        return {"project_id": context["project_id"]}
