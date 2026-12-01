"""C04 on its own: the policy decides six requests. No database, no network.

Run from the repository root:

    uv run --no-sync python packages/c04/examples/quickstart.py

C04 needs nothing else: its decisions come from the context and the permission matrix.
"""

from accel_c04 import create


def context(project, scopes):
    """The part of a C01 ExecutionContext that C04 reads."""
    return {"request_id": "req-1", "trace_id": "trace-1", "project_id": project,
            "actor": {"id": "user-1", "type": "user"}, "scopes": scopes}


policy = create({}, {})
acme = context("acme", ["knowledge:read"])
resource = {"type": "document", "project_id": "acme", "id": "handbook"}

cases = [
    ("read own document", acme, "document.read", resource),
    ("read another project", acme, "document.read", dict(resource, project_id="globex")),
    ("ingest without write scope", acme, "document.ingest", resource),
    ("unknown action", acme, "document.publish", resource),
    ("no valid context", {"project_id": "acme"}, "document.read", resource),
]
for label, ctx, action, res in cases:
    result = policy.authorize(ctx, action, res)
    if result["status"] == "success":
        print(f"{label}: allowed, needs {result['data']['required_scope']}")
    else:
        print(f"{label}: {result['error']['code']}")

print("project filter:", policy.scope_filter(acme, "document"))
