"""One error format for the whole API:

    {"error": {"code": "...", "message": "...", "request_id": "..."}}

Business code raises an `AppError` subclass; the handlers below turn our errors,
validation errors and unknown routes into that shape. Crashes are handled by
`ErrorHandlerMiddleware` so they keep the request ID.
"""

from http import HTTPStatus
from typing import ClassVar

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from control_center.shared.request_context import current_request_id


class AppError(Exception):
    """Base class for errors we raise on purpose. Subclasses only set `status` and `code`."""

    status: HTTPStatus = HTTPStatus.INTERNAL_SERVER_ERROR
    code: str = "internal_error"
    headers: ClassVar[dict[str, str] | None] = None

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class NotFoundError(AppError):
    status = HTTPStatus.NOT_FOUND
    code = "not_found"


class AuthenticationError(AppError):
    status = HTTPStatus.UNAUTHORIZED
    code = "invalid_api_key"
    headers: ClassVar[dict[str, str] | None] = {"www-authenticate": "Bearer"}  # auth scheme hint


class PermissionDeniedError(AppError):
    status = HTTPStatus.FORBIDDEN
    code = "insufficient_scope"


class ConflictError(AppError):
    status = HTTPStatus.CONFLICT
    code = "conflict"


class InvalidRequestError(AppError):
    status = HTTPStatus.BAD_REQUEST
    code = "invalid_request"


class ModelNotFoundError(AppError):
    status = HTTPStatus.NOT_FOUND
    code = "model_not_found"


class RateLimitError(AppError):
    status = HTTPStatus.TOO_MANY_REQUESTS
    code = "rate_limited"


class ProviderError(AppError):
    status = HTTPStatus.BAD_GATEWAY
    code = "provider_error"


class ProviderTimeoutError(AppError):
    status = HTTPStatus.GATEWAY_TIMEOUT
    code = "provider_timeout"


def error_response(
    status: int, code: str, message: str, headers: dict[str, str] | None = None
) -> JSONResponse:
    body = {"error": {"code": code, "message": message, "request_id": current_request_id()}}
    return JSONResponse(status_code=status, content=body, headers=headers)


async def _handle_app_error(_: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, AppError)
    return error_response(exc.status, exc.code, exc.message, exc.headers)


async def _handle_http_error(_: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, StarletteHTTPException)
    code = HTTPStatus(exc.status_code).phrase.lower().replace(" ", "_")
    return error_response(exc.status_code, code, str(exc.detail))


async def _handle_validation_error(_: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, RequestValidationError)
    first = exc.errors()[0]
    field = ".".join(str(part) for part in first["loc"])
    return error_response(422, "validation_error", f"{field}: {first['msg']}")


def register_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(AppError, _handle_app_error)
    app.add_exception_handler(StarletteHTTPException, _handle_http_error)
    app.add_exception_handler(RequestValidationError, _handle_validation_error)
