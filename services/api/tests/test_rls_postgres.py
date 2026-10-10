"""Row-Level Security gegen echtes PostgreSQL (wird bei SQLite übersprungen)."""
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import create_async_engine

from health_api import db as dbmod
from health_api.config import get_settings
from health_api.main import create_app
from health_api.ratelimit import MemoryRateLimiter
from health_api.rls import RLS_EXEMPT, policy_sql, rls_tables

from .conftest import DB_URL
from .helpers import bearer, login, make_user

pytestmark = pytest.mark.skipif(not DB_URL.startswith("postgresql"), reason="benötigt PostgreSQL")

ROLE, PW = "health_app_test", "app-test-pw"
STEPS = "HKQuantityTypeIdentifierStepCount"


async def _setup_rls(engine):
    async with engine.begin() as c:
        await c.execute(text(f"DROP ROLE IF EXISTS {ROLE}")) if False else None
        exists = (await c.execute(text("SELECT 1 FROM pg_roles WHERE rolname=:r"), {"r": ROLE})).scalar()
        if not exists:
            await c.execute(text(f"CREATE ROLE {ROLE} LOGIN PASSWORD '{PW}' NOSUPERUSER NOBYPASSRLS"))
        await c.execute(text(f"GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO {ROLE}"))
        for t in rls_tables():
            for stmt in policy_sql(t):
                await c.execute(text(stmt))


def _app_url() -> str:
    return make_url(DB_URL).set(username=ROLE, password=PW).render_as_string(hide_password=False)


@pytest.fixture
async def rls_env(engine, monkeypatch):
    await _setup_rls(engine)
    monkeypatch.setenv("HEALTH_RLS", "true")
    get_settings.cache_clear()
    app_engine = dbmod.init_engine(_app_url())  # API und Tests sprechen jetzt als eingeschränkte Rolle
    yield app_engine
    await app_engine.dispose()
    dbmod.init_engine(DB_URL)
    get_settings.cache_clear()


async def _client():
    app = create_app(limiter=MemoryRateLimiter())
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


def _batch(dev, n):
    t0 = datetime(2026, 5, 1, tzinfo=UTC)
    s = [{"hk_uuid": str(uuid.uuid4()), "start": (t0 + timedelta(days=i)).isoformat(), "end": (t0 + timedelta(days=i, minutes=1)).isoformat(), "value": 1.0, "unit": "count"} for i in range(n)]
    return {"batch_id": str(uuid.uuid4()), "device_id": dev, "data_type": STEPS, "samples": s, "anchor": None, "history_complete": False}


async def test_every_user_table_is_protected_or_explicitly_exempt():
    from health_api.models import Base
    for t in Base.metadata.sorted_tables:
        if "user_id" in t.c:
            assert t.name in rls_tables() or t.name in RLS_EXEMPT, f"{t.name}: weder RLS noch bewusst ausgenommen"


async def test_api_works_normally_under_rls_and_isolates_users(rls_env):
    async with await _client() as c:
        await make_user("a@example.com")
        await make_user("b@example.com")
        ta = (await login(c, "a@example.com", device={"name": "A", "platform": "ios"})).json()
        tb = (await login(c, "b@example.com", device={"name": "B", "platform": "ios"})).json()
        assert (await c.post("/api/v1/sync/batches", headers=bearer(ta), json=_batch(ta["device_id"], 3))).status_code == 200
        assert (await c.post("/api/v1/sync/batches", headers=bearer(tb), json=_batch(tb["device_id"], 5))).status_code == 200
        assert (await c.get("/api/v1/sync/status", headers=bearer(ta))).json()["total_samples"] == 3
        assert (await c.get("/api/v1/sync/status", headers=bearer(tb))).json()["total_samples"] == 5
        series = (await c.get(f"/api/v1/data/series?type={STEPS}", headers=bearer(tb))).json()
        assert sum(p["count"] for p in series["points"]) == 5
        assert (await c.get("/api/v1/me/export", headers=bearer(ta))).status_code == 200
        wk = {"hk_uuid": str(uuid.uuid4()), "activity_type": 37, "activity_name": "running", "start": datetime(2026, 5, 1, tzinfo=UTC).isoformat(), "end": datetime(2026, 5, 1, 1, tzinfo=UTC).isoformat(), "duration_s": 3600, "statistics": []}
        assert (await c.post("/api/v1/sync/workouts", headers=bearer(ta), json={"batch_id": str(uuid.uuid4()), "device_id": ta["device_id"], "workouts": [wk], "deleted_uuids": [], "anchor": None, "history_complete": False})).status_code == 200
        assert len((await c.get("/api/v1/workouts", headers=bearer(ta))).json()) == 1
        assert (await c.get("/api/v1/workouts", headers=bearer(tb))).json() == []


async def test_requests_with_several_transactions_stay_bound_under_rls(rls_env):
    """Regression: Nach einem commit() beginnt in derselben Anfrage eine neue Transaktion, die erneut an den Benutzer gebunden
    werden muss. Der Platzhalter dort war «%s» und scheiterte mit asyncpg (HTTP 500, z. B. bei der KI-Zustimmung)."""
    async with await _client() as c:
        await make_user("a@example.com")
        await make_user("b@example.com")
        ta = (await login(c, "a@example.com", device={"name": "A", "platform": "web"})).json()
        tb = (await login(c, "b@example.com", device={"name": "B", "platform": "web"})).json()
        r = await c.post("/api/v1/ai/consent", headers=bearer(ta), json={"general": True, "sensitive": False})
        assert r.status_code == 200, r.text
        assert r.json()["general"] is True
        # commit, danach Lesen in neuer Transaktion; eigene Zustimmung sichtbar, fremde nicht
        assert (await c.get("/api/v1/ai/status", headers=bearer(ta))).json()["consent"]["general"] is True
        assert (await c.get("/api/v1/ai/status", headers=bearer(tb))).json()["consent"]["general"] is False
        r = await c.post("/api/v1/annotations", headers=bearer(ta), json={"day": "2026-05-01", "title": "Test"})
        assert r.status_code in (200, 201), r.text
        assert len((await c.get("/api/v1/annotations", headers=bearer(ta))).json()) == 1
        assert (await c.get("/api/v1/annotations", headers=bearer(tb))).json() == []
        assert (await c.delete("/api/v1/ai/consent", headers=bearer(ta))).json()["general"] is False


async def test_database_blocks_foreign_rows_even_without_where_clause(rls_env, engine):
    async with await _client() as c:
        users = {}
        for e in ("a@example.com", "b@example.com"):
            users[e] = await make_user(e)
        ta = (await login(c, "a@example.com", device={"name": "A", "platform": "ios"})).json()
        tb = (await login(c, "b@example.com", device={"name": "B", "platform": "ios"})).json()
        await c.post("/api/v1/sync/batches", headers=bearer(ta), json=_batch(ta["device_id"], 3))
        await c.post("/api/v1/sync/batches", headers=bearer(tb), json=_batch(tb["device_id"], 5))
    a, b = users["a@example.com"].id, users["b@example.com"].id

    async with engine.connect() as su:  # Besitzer/Superuser sieht alles (Worker, Backup)
        assert (await su.execute(text("SELECT count(*) FROM health_samples"))).scalar() == 8

    async def count_as(user_id):
        async with rls_env.connect() as conn:
            if user_id:
                await conn.execute(text("SELECT set_config('app.user_id', :u, true)"), {"u": str(user_id)})
            return (await conn.execute(text("SELECT count(*) FROM health_samples"))).scalar()

    assert await count_as(None) == 0  # ohne Bindung: keine Daten, obwohl kein WHERE
    assert await count_as(a) == 3
    assert await count_as(b) == 5
    assert await count_as(uuid.uuid4()) == 0

    async with rls_env.begin() as conn:  # Schreiben in fremde Zeilen wird abgelehnt
        await conn.execute(text("SELECT set_config('app.user_id', :u, true)"), {"u": str(a)})
        with pytest.raises(DBAPIError):
            await conn.execute(text("INSERT INTO health_samples (id, user_id, hk_uuid, type, start_at, end_at, created_at) VALUES (:i, :u, :h, 'x', now(), now(), now())"), {"i": uuid.uuid4(), "u": b, "h": uuid.uuid4()})


async def test_app_role_has_no_bypass(rls_env):
    async with rls_env.connect() as conn:
        row = (await conn.execute(text("SELECT rolsuper, rolbypassrls FROM pg_roles WHERE rolname = current_user"))).one()
        assert row == (False, False)
    other = create_async_engine(DB_URL)
    await other.dispose()


async def test_migration_creates_policies_for_all_user_tables(engine):
    """Migration 0009 legt für jede Tabelle aus rls_tables() eine Richtlinie an und aktiviert RLS."""
    async with engine.connect() as c:
        # Zustand direkt nach der Migration, bevor ein Test die Richtlinien selbst setzt
        await c.execute(text("SELECT 1"))
        pols = {r[0] for r in (await c.execute(text("SELECT tablename FROM pg_policies WHERE policyname='user_isolation'")))}
        on = {r[0] for r in (await c.execute(text("SELECT relname FROM pg_class WHERE relrowsecurity")))}
    assert set(rls_tables()) <= pols
    assert set(rls_tables()) <= on
