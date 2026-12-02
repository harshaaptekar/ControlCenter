"""Map vendor HTTP failures to our error types. Shared by every HTTP-based provider."""

import json
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import httpx

from control_center.shared.errors import (
    InvalidRequestError,
    ModelNotFoundError,
    ProviderError,
    ProviderTimeoutError,
    RateLimitError,
)


def raise_for_provider_status(provider: str, status: int, body: str) -> None:
    if status < 400:
        return
    message = f"{provider}: {_vendor_message(body)}"
    if status == 400:
        raise InvalidRequestError(message)
    if status == 404:
        raise ModelNotFoundError(message)
    if status == 429:
        raise RateLimitError(message)
    if status in (401, 403):
        # Our key for the vendor is wrong: a server problem, not the caller's fault.
        raise ProviderError(f"{provider}: provider rejected Control Center's credentials.")
    raise ProviderError(message)


@asynccontextmanager
async def translate_transport_errors(provider: str) -> AsyncIterator[None]:
    """Network-level failures (timeouts, refused connections) -> our error types."""
    try:
        yield
    except httpx.TimeoutException as exc:
        raise ProviderTimeoutError(f"{provider}: request timed out.") from exc
    except httpx.TransportError as exc:
        raise ProviderError(f"{provider}: could not reach provider.") from exc


def _vendor_message(body: str) -> str:
    try:
        error = json.loads(body).get("error", {})
        return str(error.get("message") or "unknown error")
    except (ValueError, AttributeError):
        return body[:200] or "unknown error"
