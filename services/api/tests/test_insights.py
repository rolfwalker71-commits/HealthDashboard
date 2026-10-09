"""Tagesform, Trainingsbelastung, Zusammenhänge, Wochenrückblick und Notizen."""
import random
from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from health_api.db import session_maker
from health_api.insights import load_status, workout_load
from health_api.models_insights import Annotation
from health_api.models_notify import Notification
from health_api.notify.summary import send_weekly_summary

from .helpers_reports import HRV, RHR, STEPS, load_user, seed_daily, seed_sleep, seed_workouts, user_headers

INS = "/api/v1/insights"
TODAY = datetime.now(UTC).date()


def days(n: int, start_offset: int = 1):
    return [TODAY - timedelta(days=start_offset + i) for i in range(n)]


async def test_daily_form_needs_baseline_and_reflects_deviation(client):
    u, h = await user_headers(client)
    r = (await client.get(f"{INS}/daily-form", headers=h)).json()
    assert r["score"] is None and r["components"] == []
    rnd = random.Random(1)
    await seed_daily(u.id, RHR, {d: 55 + rnd.uniform(-1, 1) for d in days(30)} | {TODAY: 51.0})
    await seed_daily(u.id, HRV, {d: 50 + rnd.uniform(-2, 2) for d in days(30)} | {TODAY: 60.0})
    r = (await client.get(f"{INS}/daily-form", headers=h)).json()
    keys = {c["key"] for c in r["components"]}
    assert keys == {"resting_hr", "hrv"}
    assert r["score"] is not None and r["score"] > 70  # niedrigerer Ruhepuls und höhere HRV = besser als üblich
    assert all(c["better"] for c in r["components"])
    assert r["note"] == "statistical_only"


async def test_daily_form_is_low_when_worse_than_usual(client):
    u, h = await user_headers(client)
    rnd = random.Random(4)
    await seed_daily(u.id, RHR, {d: 55 + rnd.uniform(-1, 1) for d in days(30)} | {TODAY: 66.0})
    await seed_daily(u.id, HRV, {d: 50 + rnd.uniform(-2, 2) for d in days(30)} | {TODAY: 35.0})
    r = (await client.get(f"{INS}/daily-form", headers=h)).json()
    assert r["score"] < 30 and all(c["worse"] for c in r["components"])


async def test_daily_form_score_is_neutral_at_baseline(client):
    u, h = await user_headers(client)
    rnd = random.Random(2)
    base = {d: 55 + rnd.uniform(-2, 2) for d in days(40)}
    await seed_daily(u.id, RHR, base | {TODAY: sum(list(base.values())[:28]) / 28})
    await seed_daily(u.id, HRV, {d: 50 + rnd.uniform(-3, 3) for d in days(40)} | {TODAY: 50.0})
    r = (await client.get(f"{INS}/daily-form", headers=h)).json()
    assert 35 <= r["score"] <= 65


async def test_training_load_ratio_and_status(client):
    u, h = await user_headers(client)
    assert (await client.get(f"{INS}/training-load", headers=h)).json()["ratio"] is None
    items = [(TODAY - timedelta(days=i), "running", 8.0, 50.0, 500.0) for i in range(2, 30, 3)]
    await seed_workouts(u.id, items)
    r = (await client.get(f"{INS}/training-load", headers=h, params={"weeks": 6})).json()
    assert len(r["weeks"]) == 6 and r["method"] == "estimate"
    assert r["status"] in {"low", "optimal", "high", "very_high"} and r["ratio"] is not None
    assert sum(w["count"] for w in r["weeks"]) == len(items)
    assert 0 <= r["rest_days_7d"] <= 7
    await seed_workouts(u.id, [(TODAY, "running", 20.0, 120.0, 1500.0)] * 3)
    r2 = (await client.get(f"{INS}/training-load", headers=h)).json()
    assert r2["ratio"] > r["ratio"]


def test_load_helpers():
    assert load_status(None) == "unknown" and load_status(0.5) == "low" and load_status(1.0) == "optimal"
    assert load_status(1.4) == "high" and load_status(2.0) == "very_high"
    assert workout_load(3600, 190) > workout_load(3600, 120) > 0 and workout_load(3600, None) > 0


async def test_correlation_scan_finds_real_relation_only(client):
    u, h = await user_headers(client)
    rnd = random.Random(3)
    ds = days(60)
    sleep = {d: 6 + rnd.uniform(0, 3) for d in ds}
    await seed_sleep(u.id, sleep)
    await seed_daily(u.id, HRV, {d: 20 + 6 * sleep[d] + rnd.uniform(-1, 1) for d in ds})       # echter Zusammenhang
    await seed_daily(u.id, STEPS, {d: rnd.uniform(3000, 12000) for d in ds})                    # Zufall
    r = (await client.get(f"{INS}/correlations", headers=h, params={"days": 90})).json()
    assert r["note"] == "causation_warning"
    pairs = {(i["a"], i["b"]) for i in r["items"]}
    assert any("HeartRateVariabilitySDNN" in a + b and "sleep_asleep" in a + b for a, b in pairs)
    assert all(not ("StepCount" in a + b and "sleep" in a + b) for a, b in pairs)
    assert all(abs(i["r"]) >= 0.4 and i["n"] >= 20 and i["p"] <= 0.05 for i in r["items"])


async def test_weekly_summary_endpoint_and_validation(client):
    u, h = await user_headers(client)
    monday = TODAY - timedelta(days=TODAY.weekday() + 7)
    await seed_daily(u.id, STEPS, {monday + timedelta(days=i): 8000 + i * 100 for i in range(7)})
    await seed_daily(u.id, RHR, {monday + timedelta(days=i): 56.0 for i in range(7)} | {monday - timedelta(days=2): 58.0})
    await seed_workouts(u.id, [(monday + timedelta(days=1), "running", 5, 30, 300), (monday + timedelta(days=3), "cycling", 20, 60, 500)])
    r = (await client.get(f"{INS}/weekly-summary", headers=h)).json()
    assert r["week_start"] == monday.isoformat() and r["steps_avg"] == 8300 and r["workouts"] == 2 and r["workout_minutes"] == 90
    assert r["resting_hr_avg"] == 56.0 and r["resting_hr_prev"] == 58.0
    assert (await client.get(f"{INS}/weekly-summary", headers=h, params={"week_start": (monday + timedelta(days=1)).isoformat()})).status_code == 422


async def test_insights_respect_sharing(client):
    owner, ho = await user_headers(client, "o@example.com")
    viewer, hv = await user_headers(client, "v@example.com")
    await seed_daily(owner.id, STEPS, {d: 9000 for d in days(10)})
    r = await client.get(f"{INS}/weekly-summary", headers=hv, params={"owner": str(owner.id)})
    assert r.status_code == 403
    r = await client.get(f"{INS}/training-load", headers=hv, params={"owner": str(owner.id)})
    assert r.status_code == 403


async def test_weekly_summary_notification_only_monday_morning_and_once(client):
    u, h = await user_headers(client, timezone="Europe/Zurich")
    monday = TODAY - timedelta(days=TODAY.weekday() + 7)
    await seed_daily(u.id, STEPS, {monday + timedelta(days=i): 9000 for i in range(7)})
    user = await load_user(u.id)
    this_monday = monday + timedelta(days=7)
    from zoneinfo import ZoneInfo
    zh = ZoneInfo("Europe/Zurich")
    async with session_maker()() as db:
        early = datetime(this_monday.year, this_monday.month, this_monday.day, 5, 0, tzinfo=zh)
        assert await send_weekly_summary(db, user, early) == 0                          # zu früh
        tue = datetime.combine(this_monday + timedelta(days=1), datetime.min.time().replace(hour=9), tzinfo=zh)
        assert await send_weekly_summary(db, user, tue) == 0                            # falscher Tag
        ok = datetime(this_monday.year, this_monday.month, this_monday.day, 8, 0, tzinfo=zh)
        assert await send_weekly_summary(db, user, ok) == 1
        assert await send_weekly_summary(db, user, ok + timedelta(hours=1)) == 0        # nur einmal je Woche
        await db.commit()
    async with session_maker()() as db:
        n = (await db.scalars(select(Notification).where(Notification.user_id == u.id, Notification.kind == "weekly_summary"))).all()
    assert len(n) == 1 and "9" in n[0].body and n[0].data["steps_avg"] == 9000
    assert "ß" not in n[0].body + n[0].title


async def test_annotations_crud_validation_and_isolation(client):
    _, ha = await user_headers(client, "a@example.com")
    _, hb = await user_headers(client, "b@example.com")
    A = "/api/v1/annotations"
    body = {"day": "2026-10-01", "title": "Erkältung", "note": "leichtes Fieber", "color": "#ff6b7a"}
    c = await client.post(A, headers=ha, json=body)
    assert c.status_code == 201
    aid = c.json()["id"]
    assert [x["title"] for x in (await client.get(A, headers=ha)).json()] == ["Erkältung"]
    assert (await client.get(A, headers=hb)).json() == []
    assert (await client.put(f"{A}/{aid}", headers=hb, json={"title": "x"})).status_code == 404
    assert (await client.delete(f"{A}/{aid}", headers=hb)).status_code == 404
    up = (await client.put(f"{A}/{aid}", headers=ha, json={"title": "Ferien", "note": None})).json()
    assert up["title"] == "Ferien" and up["note"] is None and up["day"] == "2026-10-01"
    for bad in ({**body, "title": ""}, {**body, "title": "x" * 121}, {**body, "color": "red"}, {**body, "day": "kein-datum"}):
        assert (await client.post(A, headers=ha, json=bad)).status_code == 422, bad
    f = (await client.get(A, headers=ha, params={"from": "2026-11-01"})).json()
    assert f == []
    assert (await client.delete(f"{A}/{aid}", headers=ha)).status_code == 204
    assert (await client.get(A, headers=ha)).json() == []
    async with session_maker()() as db:
        assert (await db.scalars(select(Annotation))).all() == []
