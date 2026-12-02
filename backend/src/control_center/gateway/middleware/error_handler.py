"""Turns any unexpected crash into the standard JSON error, inside the request-ID scope.

Why not `app.add_exception_handler(Exception, ...)`? Starlette runs that handler in its
outermost layer, after our RequestIdMiddleware has already finished, so the 500 body
and headers would lose the request ID.
"""

import logging

from starlette.types import ASGIApp, Message, Receive, Scope, Send

from control_center.shared.errors import error_response

logger = logging.getLogger(__name__)


class ErrorHandlerMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        response_started = False

        async def tracking_send(message: Message) -> None:
            nonlocal response_started
            if message["type"] == "http.response.start":
                response_started = True
            await send(message)

        try:
            await self.app(scope, receive, tracking_send)
        except Exception:
            logger.exception("unhandled error")
            if response_started:
                # Mid-stream failure: headers are already sent, so we can only drop the connection.
                raise
            response = error_response(500, "internal_error", "Something went wrong.")
            await response(scope, receive, send)
