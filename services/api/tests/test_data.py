import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from health_api.aggregate import rebuild_user
from health_api.db import session_maker
from health_api.models import DailyAggregate, User

from .helpers import bearer, login, make_user

STEPS = "HKQuantityTypeIdentifierStepCount"
HR = "HKQuantityTypeIdentifierHeartRate"
DEV = {"name": "iPhone", "platform": "ios"}


def smp(start, value, source="iPhone", minutes=5, unit="count"):
    return {"hk_uuid": str(uuid.uuid4()), "start": start.isoformat(),
            "end": (start + timedelta(minutes=minutes)).isoformat(), "value": value, "unit": unit,
            "source_name": source}


async def setup(client):
    await make_user()
    t = (await login(client, device=DEV)).json()
    return bearer(t), t["device_id"]


async def upload(client, h, dev, type_, samples):
    r = await client.post("/api/v1/sync/batches", headers=h, json={
        "batch_id": str(uuid.uuid4()), "device_id": dev, "data_type": type_, "samples": samples,
        "deleted_uuids": [], "anchor": None, "history_complete": False})
    assert r.status_code == 200, r.text
    return r.json()


def at(day, hour=10):
    return datetime(2026, 3, day, hour, 0, tzinfo=UTC)


async def test_daily_sum_picks_single_source_no_double_count(client):
    h, dev = await setup(client)
    # iPhone und Apple Watch zählen dieselben Schritte; es darf nur eine Quelle gezählt werden
    await upload(client, h, dev, STEPS, [
        smp(at(2, 8), 1000, "iPhone"), smp(at(2, 9), 500, "iPhone"),
        smp(at(2, 8), 1100, "Apple Watch von Rolf"), smp(at(2, 9), 520, "Apple Watch von Rolf"),
    ])
    s = (await client.get(f"/api/v1/data/series?type={STEPS}&from=2026-03-01&to=2026-03-31", headers=h)).json()
    assert len(s["points"]) == 1
    p = s["points"][0]
    assert p["sum"] == 1620 and p["count"] == 4 and s["aggregation"] == "sum" and s["unit"] == "count"
    async with session_maker()() as db:
        row = await db.scalar(select(DailyAggregate))
    assert row.primary_source == "Apple Watch von Rolf"


async def test_missing_days_are_missing_not_zero(client):
    h, dev = await setup(client)
    await upload(client, h, dev, STEPS, [smp(at(1), 100), smp(at(4), 300)])
    s = (await client.get(f"/api/v1/data/series?type={STEPS}", headers=h)).json()
    assert [p["bucket"] for p in s["points"]] == ["2026-03-01", "2026-03-04"]


async def test_discrete_stats_and_week_month_buckets(client):
    h, dev = await setup(client)
    await upload(client, h, dev, HR, [smp(at(2, 8), 60, unit="count/min"), smp(at(2, 9), 80, unit="count/min"),
                                      smp(at(3, 9), 100, unit="count/min"), smp(at(20, 9), 70, unit="count/min")])
    day = (await client.get(f"/api/v1/data/series?type={HR}&bucket=day", headers=h)).json()["points"]
    assert day[0]["min"] == 60 and day[0]["max"] == 80 and day[0]["avg"] == 70
    week = (await client.get(f"/api/v1/data/series?type={HR}&bucket=week", headers=h)).json()["points"]
    assert week[0]["bucket"] == "2026-03-02" and week[0]["count"] == 3  # 02.03.2026 ist ein Montag
    assert abs(week[0]["avg"] - 80) < 1e-9 and week[0]["days"] == 2
    month = (await client.get(f"/api/v1/data/series?type={HR}&bucket=month", headers=h)).json()["points"]
    assert len(month) == 1 and month[0]["count"] == 4 and month[0]["min"] == 60 and month[0]["max"] == 100


async def test_day_uses_user_timezone(client):
    h, dev = await setup(client)
    # 23:30 UTC am 01.03. ist 00:30 am 02.03. in Europe/Zurich
    await upload(client, h, dev, STEPS, [smp(datetime(2026, 3, 1, 23, 30, tzinfo=UTC), 50)])
    s = (await client.get(f"/api/v1/data/series?type={STEPS}", headers=h)).json()
    assert s["points"][0]["bucket"] == "2026-03-02"


async def test_deletion_updates_aggregates(client):
    h, dev = await setup(client)
    a, b = smp(at(2, 8), 100), smp(at(2, 9), 50)
    await upload(client, h, dev, STEPS, [a, b])
    r = await client.post("/api/v1/sync/batches", headers=h, json={
        "batch_id": str(uuid.uuid4()), "device_id": dev, "data_type": STEPS, "samples": [],
        "deleted_uuids": [a["hk_uuid"]], "anchor": None, "history_complete": False})
    assert r.json()["deleted"] == 1
    p = (await client.get(f"/api/v1/data/series?type={STEPS}", headers=h)).json()["points"]
    assert p[0]["sum"] == 50
    r = await client.post("/api/v1/sync/batches", headers=h, json={
        "batch_id": str(uuid.uuid4()), "device_id": dev, "data_type": STEPS, "samples": [],
        "deleted_uuids": [b["hk_uuid"]], "anchor": None, "history_complete": False})
    assert (await client.get(f"/api/v1/data/series?type={STEPS}", headers=h)).json()["points"] == []


async def test_incremental_equals_rebuild(client):
    h, dev = await setup(client)
    for i in range(1, 6):
        await upload(client, h, dev, STEPS, [smp(at(i, 8), 100 * i, "iPhone"), smp(at(i, 9), 10, "Apple Watch")])
    async with session_maker()() as db:
        before = sorted((r.day, r.count, r.sum, r.primary_source) for r in await db.scalars(select(DailyAggregate)))
        user = await db.scalar(select(User))
        await rebuild_user(db, user)
        await db.commit()
    async with session_maker()() as db:
        after = sorted((r.day, r.count, r.sum, r.primary_source) for r in await db.scalars(select(DailyAggregate)))
    assert before == after and len(after) == 5


async def test_types_latest_samples_and_rebuild_endpoint(client):
    h, dev = await setup(client)
    await upload(client, h, dev, HR, [smp(at(2, 8), 61, unit="count/min"), smp(at(2, 9), 77, unit="count/min")])
    types = (await client.get("/api/v1/data/types", headers=h)).json()
    assert types[0]["type"] == HR and types[0]["count"] == 2
    latest = (await client.get(f"/api/v1/data/latest?types={HR}", headers=h)).json()
    assert latest[0]["value"] == 77
    raw = (await client.get(f"/api/v1/data/samples?type={HR}&from=2026-03-02T00:00:00Z&to=2026-03-03T00:00:00Z", headers=h)).json()
    assert [r["value"] for r in raw] == [61, 77]
    assert (await client.post("/api/v1/data/rebuild", headers=h)).json()["days"] == 1
    assert (await client.get("/api/v1/data/series?type=Nope", headers=h)).status_code == 404
    assert (await client.get(f"/api/v1/data/series?type={HR}&bucket=hour", headers=h)).status_code == 422


async def test_data_is_private_between_users(client):
    h, dev = await setup(client)
    await upload(client, h, dev, STEPS, [smp(at(2), 500)])
    await make_user("b@example.com")
    hb = bearer((await login(client, "b@example.com")).json())
    assert (await client.get("/api/v1/data/types", headers=hb)).json() == []
    assert (await client.get(f"/api/v1/data/series?type={STEPS}", headers=hb)).json()["points"] == []
    assert (await client.get(f"/api/v1/data/latest?types={STEPS}", headers=hb)).json() == []
    assert (await client.get("/api/v1/data/types")).status_code == 401


async def test_dashboards_default_crud_and_isolation(client):
    await make_user()
    h = bearer((await login(client)).json())
    lst = (await client.get("/api/v1/dashboards", headers=h)).json()
    assert len(lst) == 1 and lst[0]["name"] == "Übersicht" and len(lst[0]["widgets"]) >= 5
    assert (await client.get("/api/v1/dashboards", headers=h)).json()[0]["id"] == lst[0]["id"]  # nicht erneut angelegt

    widgets = [{"kind": "trend", "config": {"type": STEPS, "range": "90d", "bucket": "week"}, "width": 2, "height": 1},
               {"kind": "number", "title": "Gewicht", "config": {"type": "HKQuantityTypeIdentifierBodyMass"}}]
    new = (await client.post("/api/v1/dashboards", headers=h, json={"name": "Sport", "widgets": widgets})).json()
    assert [w["position"] for w in new["widgets"]] == [0, 1] and new["widgets"][0]["width"] == 2

    reordered = list(reversed(widgets))
    upd = (await client.put(f"/api/v1/dashboards/{new['id']}", headers=h, json={"name": "Sport 2", "widgets": reordered})).json()
    assert upd["name"] == "Sport 2" and upd["widgets"][0]["kind"] == "number"

    bad = await client.post("/api/v1/dashboards", headers=h, json={"name": "x", "widgets": [{"kind": "evil"}]})
    assert bad.status_code == 422

    await make_user("b@example.com")
    hb = bearer((await login(client, "b@example.com")).json())
    assert (await client.put(f"/api/v1/dashboards/{new['id']}", headers=hb, json={"name": "x"})).status_code == 404
    assert (await client.delete(f"/api/v1/dashboards/{new['id']}", headers=hb)).status_code == 404
    assert (await client.delete(f"/api/v1/dashboards/{new['id']}", headers=h)).status_code == 204
    assert len((await client.get("/api/v1/dashboards", headers=h)).json()) == 1


async def test_web_cookie_login_refresh_logout(client):
    await make_user()
    xhr = {"X-Requested-With": "health-web"}
    body = {"email": "a@example.com", "password": "correct-horse-battery"}
    assert (await client.post("/api/v1/auth/web/login", json=body)).status_code == 403  # ohne CSRF-Header
    r = await client.post("/api/v1/auth/web/login", json=body, headers=xhr)
    assert r.status_code == 200 and "refresh_token" not in r.json()
    cookie = r.headers["set-cookie"].lower()
    assert "hd_refresh=" in cookie and "httponly" in cookie and "samesite=strict" in cookie
    assert "path=/api/v1/auth/web" in cookie
    assert (await client.get("/api/v1/me", headers=bearer(r.json()))).status_code == 200

    r2 = await client.post("/api/v1/auth/web/refresh", headers=xhr)
    assert r2.status_code == 200 and r2.json()["access_token"] != r.json()["access_token"]
    assert (await client.post("/api/v1/auth/web/refresh")).status_code == 403

    out = await client.post("/api/v1/auth/web/logout", headers=xhr)
    assert out.status_code == 204
    assert (await client.post("/api/v1/auth/web/refresh", headers=xhr)).status_code == 401
    assert (await client.get("/api/v1/me", headers=bearer(r2.json()))).status_code == 401
