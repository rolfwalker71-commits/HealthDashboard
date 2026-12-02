"""Nicht migrierte Datenbank wird in /api/health klar gemeldet."""
from sqlalchemy import text

from health_api.schema_check import schema_problem


async def _set_version(engine, value):
    async with engine.begin() as c:
        await c.execute(text("DELETE FROM alembic_version"))
        if value:
            await c.execute(text("INSERT INTO alembic_version VALUES (:v)"), {"v": value})


async def test_current_schema_is_ok(client):
    assert await schema_problem() is None
    assert (await client.get("/api/health")).json()["status"] == "ok"


async def test_old_schema_is_reported(client, engine):
    await _set_version(engine, "0011")
    r = await client.get("/api/health")
    assert r.status_code == 503 and r.json()["status"] == "schema_outdated"
    assert "Stand 0011, erwartet" in r.json()["detail"]


async def test_never_migrated_and_newer_database(client, engine):
    await _set_version(engine, "9999")  # neuer als der Code (Rollback): kein Fehler
    assert await schema_problem() is None
    async with engine.begin() as c:
        await c.execute(text("DROP TABLE alembic_version"))
    assert "Stand leer" in await schema_problem()
