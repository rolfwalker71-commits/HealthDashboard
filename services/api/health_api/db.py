from collections.abc import AsyncIterator

from sqlalchemy import event
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine

from .config import get_settings

_engine: AsyncEngine | None = None
_maker: async_sessionmaker[AsyncSession] | None = None


def init_engine(url: str | None = None) -> AsyncEngine:
    global _engine, _maker
    url = url or get_settings().database_url
    _engine = create_async_engine(url, pool_pre_ping=True)
    if url.startswith("sqlite"):  # Fremdschlüssel (z. B. ON DELETE CASCADE) wie in PostgreSQL erzwingen
        @event.listens_for(_engine.sync_engine, "connect")
        def _fk_on(dbapi_conn, _record):
            cur = dbapi_conn.cursor()
            cur.execute("PRAGMA foreign_keys=ON")
            cur.close()
    _maker = async_sessionmaker(_engine, expire_on_commit=False)
    return _engine


def get_engine() -> AsyncEngine:
    return _engine or init_engine()


async def get_session() -> AsyncIterator[AsyncSession]:
    if _maker is None:
        init_engine()
    assert _maker is not None
    async with _maker() as session:
        yield session


def session_maker() -> async_sessionmaker[AsyncSession]:
    if _maker is None:
        init_engine()
    assert _maker is not None
    return _maker
