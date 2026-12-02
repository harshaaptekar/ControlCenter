"""Shared fixtures. Integration tests use a real Postgres (TEST_DATABASE_URL).

Locally: `docker compose up -d postgres`, then `make test`. The test database is created
and migrated automatically; tables are emptied after each test.
"""

import asyncio
import os
from collections.abc import Iterator
from datetime import datetime

import asyncpg
import pytest
from pydantic import SecretStr
from sqlalchemy import make_url, text

from control_center.control_api.services.keys import AppService, KeyService
from control_center.shared.config import Environment, Settings
from control_center.shared.db.migrate import upgrade
from control_center.shared.db.session import Database
from control_center.shared.errors import NotFoundError
from control_center.shared.security.api_keys import ApiKeyHasher

TEST_DATABASE_URL = os.environ.get(
    "TEST_DATABASE_URL",
    "postgresql+asyncpg://control_center:control_center@localhost:5432/control_center_test",
)
TEST_PEPPER = "test-pepper"


async def _create_database_if_missing(url: str) -> None:
    target = make_url(url)
    admin_url = target.set(drivername="postgresql", database="postgres")
    try:
        conn = await asyncpg.connect(admin_url.render_as_string(hide_password=False))
    except OSError as exc:
        pytest.exit(f"Postgres not reachable for tests ({exc}). Run: docker compose up -d postgres")
    try:
        exists = await conn.fetchval(
            "SELECT 1 FROM pg_database WHERE datname = $1", target.database
        )
        if not exists:
            await conn.execute(f'CREATE DATABASE "{target.database}"')
    finally:
        await conn.close()


@pytest.fixture(scope="session")
def database_url() -> str:
    asyncio.run(_create_database_if_missing(TEST_DATABASE_URL))
    upgrade(TEST_DATABASE_URL)  # tests double as a check that migrations apply cleanly
    return TEST_DATABASE_URL


@pytest.fixture
def settings(database_url: str) -> Settings:
    return Settings(
        environment=Environment.TEST,
        database_url=database_url,
        gemini_api_key=SecretStr("test-key"),
        api_key_pepper=SecretStr(TEST_PEPPER),
        _env_file=None,
    )


@pytest.fixture
def hasher() -> ApiKeyHasher:
    return ApiKeyHasher(TEST_PEPPER)


class Seeder:
    """Creates apps/keys through the real services. Sync, so it works from sync tests."""

    def __init__(self, database_url: str, hasher: ApiKeyHasher) -> None:
        self._url = database_url
        self._hasher = hasher

    def key(
        self,
        app: str = "demo",
        scopes: list[str] | None = None,
        expires_at: datetime | None = None,
    ) -> tuple[str, str]:
        """Returns (key_id, plaintext). Creates the app on first use."""

        async def run() -> tuple[str, str]:
            db = Database(self._url)
            try:
                async with db.session() as session, session.begin():
                    apps = AppService(session)
                    try:
                        await apps.get(app)
                    except NotFoundError:
                        await apps.create(name=app, slug=app)
                    created = await KeyService(session, self._hasher).create(
                        app, "test", scopes, expires_at
                    )
                    return str(created.key.id), created.plaintext
            finally:
                await db.dispose()

        return asyncio.run(run())

    def revoke(self, key_id: str) -> None:
        self.execute(f"UPDATE api_keys SET revoked_at = now() WHERE id = '{key_id}'")

    def execute(self, sql: str) -> None:
        async def run() -> None:
            db = Database(self._url)
            try:
                async with db.engine.begin() as conn:
                    await conn.execute(text(sql))
            finally:
                await db.dispose()

        asyncio.run(run())


@pytest.fixture
def seed(database_url: str, hasher: ApiKeyHasher) -> Iterator[Seeder]:
    seeder = Seeder(database_url, hasher)
    yield seeder
    seeder.execute("TRUNCATE apps, api_keys CASCADE")
