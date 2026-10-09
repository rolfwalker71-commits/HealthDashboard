from collections.abc import AsyncIterator

from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine

from .config import get_settings

_engine: AsyncEngine | None = None
_maker: async_sessionmaker[AsyncSession] | None = None


def init_engine(url: str | None = None) -> AsyncEngine:
    global _engine, _maker
    _engine = create_async_engine(url or get_settings().database_url, pool_pre_ping=True)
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
