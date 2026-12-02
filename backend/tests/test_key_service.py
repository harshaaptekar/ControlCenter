from collections.abc import AsyncIterator

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from control_center.control_api.services.keys import AppService, KeyService
from control_center.shared.db.session import Database
from control_center.shared.errors import ConflictError, InvalidRequestError
from control_center.shared.security.api_keys import ApiKeyHasher


@pytest.fixture
async def session(database_url: str) -> AsyncIterator[AsyncSession]:
    """Each test runs in a transaction that is rolled back: nothing is left behind."""
    db = Database(database_url)
    async with db.session() as session:
        await session.begin()
        yield session
        await session.rollback()
    await db.dispose()


async def test_create_app_validates_slug(session: AsyncSession) -> None:
    with pytest.raises(InvalidRequestError):
        await AppService(session).create(name="Bad", slug="Not A Slug")


async def test_duplicate_slug_is_conflict(session: AsyncSession) -> None:
    await AppService(session).create(name="DocMate", slug="docmate")
    with pytest.raises(ConflictError):
        await AppService(session).create(name="DocMate 2", slug="docmate")


async def test_plaintext_key_is_never_stored(session: AsyncSession, hasher: ApiKeyHasher) -> None:
    await AppService(session).create(name="DocMate", slug="docmate")
    created = await KeyService(session, hasher).create("docmate", "prod")

    rows = (await session.execute(text("SELECT api_keys::text FROM api_keys"))).scalars().all()
    assert created.plaintext not in " ".join(rows)
    assert created.key.key_hash == hasher.hash(created.plaintext)


async def test_unknown_scope_is_rejected(session: AsyncSession, hasher: ApiKeyHasher) -> None:
    await AppService(session).create(name="DocMate", slug="docmate")
    with pytest.raises(InvalidRequestError):
        await KeyService(session, hasher).create("docmate", "prod", scopes=["admin"])


async def test_revoke_is_idempotent(session: AsyncSession, hasher: ApiKeyHasher) -> None:
    await AppService(session).create(name="DocMate", slug="docmate")
    keys = KeyService(session, hasher)
    created = await keys.create("docmate", "prod")

    first = (await keys.revoke(created.key.id)).revoked_at
    second = (await keys.revoke(created.key.id)).revoked_at
    assert first is not None and first == second
