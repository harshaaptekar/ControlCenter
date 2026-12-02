from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)


class Database:
    """Owns the connection pool. One instance per process, created at startup."""

    def __init__(self, url: str) -> None:
        # pool_pre_ping: drop connections the server closed (e.g. after a DB restart).
        self.engine: AsyncEngine = create_async_engine(url, pool_pre_ping=True)
        self._sessions = async_sessionmaker(self.engine, expire_on_commit=False)

    def session(self) -> AsyncSession:
        """A unit of work. Use as `async with db.session() as s, s.begin(): ...`."""
        return self._sessions()

    async def dispose(self) -> None:
        await self.engine.dispose()
