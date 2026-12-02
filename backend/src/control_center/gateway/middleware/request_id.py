"""Gives every request an ID, stores it in the request context, and returns it in a header.

Written as a pure ASGI middleware (not Starlette's BaseHTTPMiddleware) because it
does not buffer the response, so SSE streaming passes through untouched.
"""

import re
import uuid

from starlette.datastructures import MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from control_center.shared.request_context import request_id_var

HEADER = "x-request-id"
# Accept a caller's ID only if it looks safe (it ends up in logs and responses).
_SAFE_ID = re.compile(r"^[A-Za-z0-9._-]{1,64}$")


class RequestIdMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        request_id = self._incoming_id(scope) or uuid.uuid4().hex
        token = request_id_var.set(request_id)

        async def send_with_header(message: Message) -> None:
            if message["type"] == "http.response.start":
                MutableHeaders(scope=message)[HEADER] = request_id
            await send(message)

        try:
            await self.app(scope, receive, send_with_header)
        finally:
            request_id_var.reset(token)

    @staticmethod
    def _incoming_id(scope: Scope) -> str | None:
        for name, value in scope["headers"]:
            if name.decode("latin-1") == HEADER:
                candidate = value.decode("latin-1")
                return candidate if _SAFE_ID.match(candidate) else None
        return None
