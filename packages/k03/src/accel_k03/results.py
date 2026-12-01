"""Small helpers that build C01 Result dicts (the same shape in every K module)."""

from typing import Any, Mapping

from accel_contracts import make_error


def success(ctx: Mapping[str, Any], data: Any) -> dict[str, Any]:
    return {"status": "success", "trace_id": ctx["trace_id"], "data": data}


def failed(ctx: Mapping[str, Any] | None, code: str, message: str, **extra: Any) -> dict[str, Any]:
    trace_id = ctx["trace_id"] if ctx else "trace-unknown"
    return {"status": "failed", "trace_id": trace_id, "error": make_error(code, message, **extra)}
