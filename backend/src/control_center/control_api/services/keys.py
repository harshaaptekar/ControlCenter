"""Managing apps and API keys (control plane). Used by the CLI now, the control API later.

Services add/flush only; the caller owns the transaction (commit or roll back), so several
service calls can share one unit of work.
"""

import re
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy.ext.asyncio import AsyncSession

from control_center.shared.db.models import ALL_SCOPES, ApiKey, App
from control_center.shared.db.repositories import ApiKeyRepository, AppRepository
from control_center.shared.errors import ConflictError, InvalidRequestError, NotFoundError
from control_center.shared.security.api_keys import ApiKeyHasher

_SLUG = re.compile(r"^[a-z0-9][a-z0-9-]{1,62}$")


@dataclass(frozen=True, slots=True)
class CreatedKey:
    key: ApiKey
    plaintext: str  # return to the caller once; it is never stored or shown again


class AppService:
    def __init__(self, session: AsyncSession) -> None:
        self._apps = AppRepository(session)
        self._session = session

    async def create(self, name: str, slug: str) -> App:
        if not _SLUG.match(slug):
            raise InvalidRequestError("slug must be 2-63 chars: lowercase letters, digits, '-'.")
        if await self._apps.get_by_slug(slug):
            raise ConflictError(f"An app with slug '{slug}' already exists.")
        app = App(name=name, slug=slug, settings={})
        self._apps.add(app)
        await self._session.flush()
        return app

    async def get(self, slug: str) -> App:
        app = await self._apps.get_by_slug(slug)
        if app is None:
            raise NotFoundError(f"App '{slug}' not found.")
        return app


class KeyService:
    def __init__(self, session: AsyncSession, hasher: ApiKeyHasher) -> None:
        self._apps = AppService(session)
        self._keys = ApiKeyRepository(session)
        self._hasher = hasher
        self._session = session

    async def create(
        self,
        app_slug: str,
        name: str,
        scopes: list[str] | None = None,
        expires_at: datetime | None = None,
    ) -> CreatedKey:
        scopes = scopes or list(ALL_SCOPES)
        if unknown := set(scopes) - set(ALL_SCOPES):
            raise InvalidRequestError(f"Unknown scopes: {sorted(unknown)}")
        app = await self._apps.get(app_slug)
        generated = self._hasher.generate()
        key = ApiKey(
            app_id=app.id,
            name=name,
            key_prefix=generated.display_prefix,
            key_hash=generated.hash,
            scopes=scopes,
            expires_at=expires_at,
        )
        self._keys.add(key)
        await self._session.flush()
        return CreatedKey(key=key, plaintext=generated.plaintext)

    async def revoke(self, key_id: uuid.UUID) -> ApiKey:
        key = await self._keys.get(key_id)
        if key is None:
            raise NotFoundError(f"Key '{key_id}' not found.")
        key.revoked_at = key.revoked_at or datetime.now(UTC)  # revoking twice is a no-op
        await self._session.flush()
        return key

    async def list(self, app_slug: str) -> list[ApiKey]:
        app = await self._apps.get(app_slug)
        return await self._keys.list_for_app(app.id)
