"""Small helpers that build C01 Result dicts (the same shape in every K module)."""

from typing import Any, Mapping

from accel_contracts import make_error


def success(ctx: Mapping[str, Any], data: Any) -> dict[str, Any]:
    """A success result carrying the caller's trace id."""
    return {"status": "success", "trace_id": ctx["trace_id"], "data": data}


def failed(ctx: Mapping[str, Any] | None, code: str, message: str, **extra: Any) -> dict[str, Any]:
    """A failed result with a C01 error. ``trace-unknown`` is used when there is no context to take a trace id from."""
    trace_id = ctx["trace_id"] if ctx else "trace-unknown"
    return {"status": "failed", "trace_id": trace_id, "error": make_error(code, message, **extra)}
