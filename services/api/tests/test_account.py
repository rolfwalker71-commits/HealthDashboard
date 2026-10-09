import io
import json
import uuid
import zipfile
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select, text

from health_api.account import SKIP_TABLES, apply_ledger, exportable_tables
from health_api.db import session_maker
from health_api.models import Base, HealthSample, User
from health_api.security import hash_password

from .helpers import PASSWORD, bearer, login, make_user

STEPS = "HKQuantityTypeIdentifierStepCount"
T0 = datetime(2026, 5, 1, 7, 0, tzinfo=UTC)
DEV = {"name": "iPhone", "platform": "ios"}


async def person(client, email, role="member"):
    u = await make_user(email, role=role)
    t = (await login(client, email, device=DEV)).json()
    return u, bearer(t), t["device_id"]


async def put(client, h, dev, n=2):
    s = [{"hk_uuid": str(uuid.uuid4()), "start": (T0 + timedelta(days=i)).isoformat(), "end": (T0 + timedelta(days=i, minutes=5)).isoformat(), "value": 10.0 + i, "unit": "count", "source_name": "W"} for i in range(n)]
    await client.post("/api/v1/sync/batches", headers=h, json={"batch_id": str(uuid.uuid4()), "device_id": dev, "data_type": STEPS, "samples": s, "anchor": "ANKER", "history_complete": True})
    wk = {"hk_uuid": str(uuid.uuid4()), "activity_type": 37, "activity_name": "running", "start": T0.isoformat(), "end": (T0 + timedelta(minutes=10)).isoformat(), "duration_s": 600, "distance_m": 2000,
          "statistics": [{"type": "HKQuantityTypeIdentifierHeartRate", "avg": 150}]}
    await client.post("/api/v1/sync/workouts", headers=h, json={"batch_id": str(uuid.uuid4()), "device_id": dev, "workouts": [wk], "deleted_uuids": [], "anchor": "a", "history_complete": True})
    await client.post(f"/api/v1/sync/workouts/{wk['hk_uuid']}/route", headers=h, json={"device_id": dev, "offset": 0, "points": [{"t": T0.isoformat(), "lat": 47.0, "lon": 8.0}]})


def read_zip(content: bytes) -> dict[str, list[dict]]:
    z = zipfile.ZipFile(io.BytesIO(content))
    return {n[:-6]: [json.loads(line) for line in z.read(n).decode().splitlines()] for n in z.namelist() if n.endswith(".jsonl")} | {"_manifest": json.loads(z.read("manifest.json"))}


async def test_export_contains_own_data_only_and_no_secrets(client):
    a, ha, deva = await person(client, "a@example.com")
    b, hb, devb = await person(client, "b@example.com")
    await put(client, ha, deva)
    await put(client, hb, devb, n=5)
    r = await client.get("/api/v1/me/export", headers=ha)
    assert r.status_code == 200 and r.headers["content-type"] == "application/zip"
    data = read_zip(r.content)
    assert len(data["health_samples"]) == 2 and len(data["workouts"]) == 1
    assert len(data["workout_statistics"]) == 1 and len(data["route_points"]) == 1  # über Fremdschlüssel erreicht
    assert {row["user_id"] for row in data["health_samples"]} == {str(a.id)}
    assert data["users"][0]["email"] == "a@example.com" and len(data["users"]) == 1
    blob = r.content + b"".join(json.dumps(v).encode() for v in data.values())
    for secret in ("password_hash", "refresh_token_hash", "token_hash"):
        assert secret.encode() not in blob
    assert "argon2" not in json.dumps(data)
    assert data["_manifest"]["user_id"] == str(a.id) and data["_manifest"]["tables"]["health_samples"] == 2
    assert "sync_states" in data and data["sync_states"][0]["anchor"] == "ANKER"
    assert (await client.get("/api/v1/me/export")).status_code == 401


async def test_export_is_rate_limited(client):
    _, h, _ = await person(client, "a@example.com")
    codes = [(await client.get("/api/v1/me/export", headers=h)).status_code for _ in range(4)]
    assert codes == [200, 200, 200, 429]


async def test_every_user_owned_table_is_exportable():
    """Neue benutzerbezogene Tabellen müssen im Export landen (Schutz vor vergessenen Tabellen)."""
    names = {t.name for t in exportable_tables()}
    assert {"users", "health_samples", "workouts", "route_points", "daily_aggregates", "dashboards", "dashboard_widgets", "sync_states", "devices", "sharing_grants"} <= names
    unowned = []
    for t in Base.metadata.sorted_tables:
        if t.name in names or t.name in SKIP_TABLES:
            continue
        if "user_id" in t.c:
            unowned.append(t.name)
    assert unowned == []


async def test_delete_account_requires_password_and_removes_everything(client, tmp_path, monkeypatch):
    ledger = tmp_path / "ledger" / "deletions.log"
    monkeypatch.setenv("HEALTH_DELETION_LEDGER", str(ledger))
    from health_api.config import get_settings
    get_settings.cache_clear()
    admin, hadm, _ = await person(client, "admin@example.com", role="admin")
    u, h, dev = await person(client, "user@example.com")
    await put(client, h, dev)
    assert (await client.request("DELETE", "/api/v1/me", headers=h, json={"password": "falsch"})).status_code == 400
    assert (await client.request("DELETE", "/api/v1/me", headers=h, json={"password": PASSWORD})).status_code == 204
    async with session_maker()() as db:
        for table in Base.metadata.sorted_tables:
            for col in ("user_id", "owner_id", "grantee_id"):
                if col in table.c and table.name not in ("audit_events",):
                    n = await db.scalar(select(func.count()).select_from(table).where(table.c[col] == u.id))
                    assert n == 0, f"{table.name}.{col} enthält noch Daten"
        assert await db.scalar(select(func.count()).select_from(HealthSample)) == 0
        assert await db.get(User, u.id) is None
    assert (await client.get("/api/v1/me", headers=h)).status_code == 401
    lines = ledger.read_text().splitlines()
    assert json.loads(lines[0])["user_id"] == str(u.id) and "email" not in lines[0]
    get_settings.cache_clear()


async def test_last_admin_cannot_delete_self_and_admin_delete_rules(client):
    admin, hadm, _ = await person(client, "admin@example.com", role="admin")
    u, h, dev = await person(client, "user@example.com")
    assert (await client.request("DELETE", "/api/v1/me", headers=hadm, json={"password": PASSWORD})).status_code == 409
    assert (await client.delete(f"/api/v1/admin/users/{u.id}", headers=h)).status_code == 403  # Mitglied darf nicht
    assert (await client.delete(f"/api/v1/admin/users/{admin.id}", headers=hadm)).status_code == 400
    assert (await client.delete(f"/api/v1/admin/users/{uuid.uuid4()}", headers=hadm)).status_code == 404
    await put(client, h, dev)
    assert (await client.delete(f"/api/v1/admin/users/{u.id}", headers=hadm)).status_code == 204
    async with session_maker()() as db:
        assert await db.scalar(select(func.count()).select_from(HealthSample)) == 0
    assert (await login(client, "user@example.com")).status_code == 401


async def test_ledger_reapplies_deletions_after_restore(engine, tmp_path):
    """Simuliert eine Wiederherstellung: das gelöschte Konto ist aus dem alten Backup wieder da und wird erneut gelöscht."""
    uid = uuid.uuid4()
    ledger = tmp_path / "deletions.log"
    ledger.write_text(json.dumps({"user_id": str(uid), "deleted_at": "2026-10-01T00:00:00+00:00"}) + "\nkaputt\n" + json.dumps({"user_id": str(uuid.uuid4())}) + "\n")
    async with session_maker()() as db:
        db.add(User(id=uid, email="back@example.com", password_hash=hash_password("x" * 12), display_name="Zurück"))
        db.add(User(email="bleibt@example.com", password_hash=hash_password("x" * 12), display_name="Bleibt"))
        await db.commit()
        assert await apply_ledger(db, str(ledger)) == 1
        remaining = list(await db.scalars(select(User.email)))
        assert remaining == ["bleibt@example.com"]
    async with session_maker()() as db:
        assert await apply_ledger(db, str(tmp_path / "gibt-es-nicht.log")) == 0
        await db.execute(text("select 1"))
