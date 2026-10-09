import os

os.environ.setdefault("HEALTH_SECRET_KEY", "test-secret-key-test-secret-key-0123456789")
os.environ.setdefault("HEALTH_PASSWORD_MIN_LENGTH", "12")

import pytest  # noqa: E402
from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from httpx import ASGITransport, AsyncClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from health_api import db as dbmod  # noqa: E402
from health_api.main import create_app  # noqa: E402
from health_api.models import Base  # noqa: E402
from health_api.ratelimit import MemoryRateLimiter  # noqa: E402

# Standard: SQLite-Datei; in CI mit TEST_DATABASE_URL gegen PostgreSQL.
DB_URL = os.environ.get("TEST_DATABASE_URL", "sqlite+aiosqlite:///./test.db")


def alembic_config(url: str) -> Config:
    cfg = Config(os.path.join(os.path.dirname(__file__), "..", "alembic.ini"))
    cfg.set_main_option("script_location", os.path.join(os.path.dirname(__file__), "..", "alembic"))
    cfg.set_main_option("sqlalchemy.url", url)
    return cfg


@pytest.fixture(scope="session")
def db_url() -> str:
    return DB_URL


@pytest.fixture
async def engine(db_url):
    """Frisches Schema pro Test, aufgebaut über die Alembic-Migration."""
    eng = dbmod.init_engine(db_url)
    async with eng.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.execute(text("DROP TABLE IF EXISTS alembic_version"))
    import asyncio
    await asyncio.to_thread(command.upgrade, alembic_config(db_url), "head")
    yield eng
    await eng.dispose()


@pytest.fixture
async def client(engine):
    app = create_app(limiter=MemoryRateLimiter())
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c
