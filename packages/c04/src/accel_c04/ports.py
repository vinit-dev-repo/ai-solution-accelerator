"""C04 port: the authorization decision that every read and write goes through.

Consumers import this module only. ``project_id`` always comes from the ExecutionContext,
never from a caller-supplied argument; a resource in another project is denied whatever scopes
the caller holds.
"""

from __future__ import annotations

from typing import NotRequired, Protocol, Required, TypedDict, runtime_checkable

from accel_contracts.types import ExecutionContext, Result


class ResourceRef(TypedDict):
    """The resource a request is about. ``project_id`` must match the caller's project; ``id`` is optional."""

    type: Required[str]
    project_id: Required[str]
    id: NotRequired[str]


class ScopeFilter(TypedDict):
    """Filter a search or listing must apply. Its only field is the caller's project."""

    project_id: str  # the only field in the skeleton


class PolicyDecision(TypedDict):
    """Data of a ``success`` result from ``authorize``: what was allowed, and for which project and scope."""

    allowed: bool
    action: str
    resource_type: str
    project_id: str
    required_scope: str


@runtime_checkable
class Policy(Protocol):
    """The authorization port. Implemented by the ``default`` provider in ``policy.Authorizer``."""

    def authorize(self, ctx: ExecutionContext, action: str, resource: ResourceRef) -> Result:
        """``success`` with a PolicyDecision when allowed; otherwise ``failed`` (auth.forbidden or
        auth.unauthenticated, or validation.invalid_input for a malformed resource)."""
        ...

    def scope_filter(self, ctx: ExecutionContext, resource_type: str) -> ScopeFilter:
        """The filter a search or listing applies before ranking. Raises ContractError when the
        context or resource type is unusable, so a caller that does not handle it fails closed."""
        ...
