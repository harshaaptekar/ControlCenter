"""Per-request values that any code can read without passing them through every function."""

from contextvars import ContextVar

# ContextVar is safe with asyncio: each request (task) sees its own value.
request_id_var: ContextVar[str | None] = ContextVar("request_id", default=None)


def current_request_id() -> str | None:
    return request_id_var.get()
