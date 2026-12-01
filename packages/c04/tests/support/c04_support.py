"""Helpers shared by the C04 test tiers. Not a test module."""

import uuid
from typing import Any, Iterable


def make_ctx(project: str = "acme", scopes: Iterable[str] = ("knowledge:read", "knowledge:write"),
             trace: str = "trace-0001") -> dict[str, Any]:
    """A valid ExecutionContext for one project with the given scopes."""
    return {
        "request_id": f"req-{uuid.uuid4().hex[:12]}",
        "trace_id": trace,
        "project_id": project,
        "actor": {"id": "user-1", "type": "user"},
        "scopes": list(scopes),
    }


def resource(resource_type: str, project: str = "acme", resource_id: str | None = None) -> dict[str, str]:
    ref = {"type": resource_type, "project_id": project}
    if resource_id is not None:
        ref["id"] = resource_id
    return ref
