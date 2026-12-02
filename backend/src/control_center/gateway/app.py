"""App factory for the gateway service.

`create_app()` builds a fresh app each call, so tests get a clean instance and
the same code runs under uvicorn locally and under Lambda Web Adapter on AWS.
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from control_center.gateway.api import chat, health
from control_center.gateway.auth.authenticator import ApiKeyAuthenticator
from control_center.gateway.middleware.error_handler import ErrorHandlerMiddleware
from control_center.gateway.middleware.request_id import RequestIdMiddleware
from control_center.gateway.providers.registry import ProviderRegistry
from control_center.shared.config import Settings, get_settings
from control_center.shared.db.session import Database
from control_center.shared.errors import register_error_handlers
from control_center.shared.security.api_keys import ApiKeyHasher

# Fail fast on connect; allow long gaps between tokens for slow reasoning models.
PROVIDER_TIMEOUT = httpx.Timeout(connect=5.0, read=120.0, write=30.0, pool=5.0)


def create_app(
    settings: Settings | None = None,
    http_transport: httpx.AsyncBaseTransport | None = None,
) -> FastAPI:
    """`http_transport` lets tests swap the network for a fake provider."""
    settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        # One HTTP client (connection pool) for the whole process: TLS connections to
        # providers are reused across requests, which saves ~100 ms per call.
        db = Database(settings.database_url)
        hasher = ApiKeyHasher(settings.api_key_pepper.get_secret_value())
        app.state.authenticator = ApiKeyAuthenticator(db, hasher)
        try:
            async with httpx.AsyncClient(
                timeout=PROVIDER_TIMEOUT, transport=http_transport
            ) as http:
                app.state.registry = ProviderRegistry.from_settings(settings, http)
                yield
        finally:
            # Shutdown (SIGTERM): close provider connections and DB pool cleanly.
            await db.dispose()

    app = FastAPI(title="Control Center Gateway", version="0.1.0", lifespan=lifespan)

    # Middleware added last runs first (outermost). Request order:
    # RequestId -> ErrorHandler -> CORS -> routes. So every response, even a crash, has an ID.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["x-request-id"],
    )
    app.add_middleware(ErrorHandlerMiddleware)
    app.add_middleware(RequestIdMiddleware)

    register_error_handlers(app)
    app.include_router(health.router)
    app.include_router(chat.router)
    return app


app = create_app()
