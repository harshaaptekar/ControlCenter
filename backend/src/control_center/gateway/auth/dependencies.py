"""FastAPI dependencies that protect routes.

Why a dependency and not middleware? Routes declare exactly what they need
(`Depends(require_scope(Scope.CHAT))`), public routes like /healthz stay public without
an allow-list, and the route receives a typed AuthContext instead of digging in request.state.
"""

from collections.abc import Awaitable, Callable

from fastapi import Request

from control_center.gateway.auth.authenticator import ApiKeyAuthenticator, AuthContext
from control_center.shared.db.models import Scope
from control_center.shared.errors import PermissionDeniedError


def extract_api_key(request: Request) -> str | None:
    """OpenAI SDKs send `Authorization: Bearer`; Anthropic SDKs send `x-api-key`."""
    authorization = request.headers.get("authorization", "")
    scheme, _, token = authorization.partition(" ")
    if scheme.lower() == "bearer" and token:
        return token.strip()
    return request.headers.get("x-api-key")


async def authenticate(request: Request) -> AuthContext:
    authenticator: ApiKeyAuthenticator = request.app.state.authenticator
    auth = await authenticator.authenticate(extract_api_key(request))
    request.state.auth = auth
    return auth


def require_scope(scope: Scope) -> Callable[[Request], Awaitable[AuthContext]]:
    async def dependency(request: Request) -> AuthContext:
        auth = await authenticate(request)
        if scope not in auth.scopes:
            raise PermissionDeniedError(f"This API key is missing the '{scope}' scope.")
        return auth

    return dependency
