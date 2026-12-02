"""Repositories: the only code that builds queries. Services never write SQL."""

import uuid
from datetime import datetime

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload

from control_center.shared.db.models import ApiKey, App


class AppRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    def add(self, app: App) -> None:
        self._session.add(app)

    async def get_by_slug(self, slug: str) -> App | None:
        result = await self._session.execute(select(App).where(App.slug == slug))
        return result.scalar_one_or_none()


class ApiKeyRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    def add(self, key: ApiKey) -> None:
        self._session.add(key)

    async def get(self, key_id: uuid.UUID) -> ApiKey | None:
        return await self._session.get(ApiKey, key_id)

    async def find_active_by_hash(self, key_hash: str, now: datetime) -> ApiKey | None:
        """One indexed query: the key, its app, and only if not revoked or expired."""
        query = (
            select(ApiKey)
            .options(joinedload(ApiKey.app))
            .where(
                ApiKey.key_hash == key_hash,
                ApiKey.revoked_at.is_(None),
                or_(ApiKey.expires_at.is_(None), ApiKey.expires_at > now),
            )
        )
        result = await self._session.execute(query)
        return result.scalar_one_or_none()

    async def list_for_app(self, app_id: uuid.UUID) -> list[ApiKey]:
        query = select(ApiKey).where(ApiKey.app_id == app_id).order_by(ApiKey.created_at)
        result = await self._session.execute(query)
        return list(result.scalars())
