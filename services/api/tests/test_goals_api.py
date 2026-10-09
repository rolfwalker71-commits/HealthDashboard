from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import func, select

from health_api.db import session_maker
from health_api.models import User
from health_api.models_notify import Goal, Notification, NotificationEvent, NotificationSetting, PushSubscription
from health_api.models_reports import Report, ReportSchedule
from health_api.notify.goals import aggregate, evaluate, period_bounds

from .helpers_reports import STEPS, WEIGHT, load_user, seed_daily, seed_workouts, user_headers

G = "/api/v1/goals"


def test_period_bounds():
    assert period_bounds("day", date(2026, 10, 9)) == (date(2026, 10, 9),) * 2
    assert period_bounds("week", date(2026, 10, 9)) == (date(2026, 10, 5), date(2026, 10, 11))
    assert period_bounds("month", date(2026, 2, 10)) == (date(2026, 2, 1), date(2026, 2, 28))
    assert period_bounds("month", date(2026, 12, 31)) == (date(2026, 12, 1), date(2026, 12, 31))


def test_evaluate_and_aggregate():
    assert evaluate("gte", 10000, 5000) == dict(progress_pct=50.0, achieved=False, has_data=True)
    assert evaluate("gte", 10000, 12000) == dict(progress_pct=100.0, achieved=True, has_data=True)
    assert evaluate("lte", 80, 75)["achieved"] is True and evaluate("lte", 80, 75)["progress_pct"] == 100.0
    assert evaluate("lte", 80, 100) == dict(progress_pct=80.0, achieved=False, has_data=True)
    assert evaluate("gte", 10000, None) == dict(progress_pct=0.0, achieved=False, has_data=False)
    v = {date(2026, 10, 5): 2.0, date(2026, 10, 6): 4.0, date(2026, 10, 20): 99.0}
    s, e = date(2026, 10, 5), date(2026, 10, 11)
    assert aggregate(v, "sum", s, e) == 6 and aggregate(v, "avg", s, e) == 3 and aggregate(v, "latest", s, e) == 4
    assert aggregate(v, "sum", date(2026, 11, 1), date(2026, 11, 30)) is None


async def test_goal_crud_and_validation(client):
    _, h = await user_headers(client)
    body = {"metric": STEPS, "period": "day", "target": 10000}
    r = await client.post(G, headers=h, json=body)
    assert r.status_code == 201
    g = r.json()
    assert g["comparison"] == "gte" and g["enabled"] is True
    assert (await client.get(G, headers=h)).json()[0]["id"] == g["id"]
    u = (await client.put(f"{G}/{g['id']}", headers=h, json={"target": 8000, "period": "week", "enabled": False})).json()
    assert (u["target"], u["period"], u["enabled"]) == (8000, "week", False)
    for bad in ({**body, "metric": "HKQuantityTypeIdentifierNope"}, {**body, "target": 0}, {**body, "period": "year"},
                {**body, "comparison": "eq"}, {**body, "metric": "HKCategoryTypeIdentifierSleepAnalysis"}):
        assert (await client.post(G, headers=h, json=bad)).status_code == 422, bad
    assert (await client.post(G, headers=h, json={"metric": "virtual:workout_distance_km", "period": "week", "target": 30})).status_code == 201
    assert (await client.delete(f"{G}/{g['id']}", headers=h)).status_code == 204
    assert len((await client.get(G, headers=h)).json()) == 1
    assert (await client.put(f"{G}/{g['id']}", headers=h, json={"target": 1})).status_code == 404


async def test_goal_tenant_isolation(client):
    _, ha = await user_headers(client, "a@example.com")
    _, hb = await user_headers(client, "b@example.com")
    g = (await client.post(G, headers=ha, json={"metric": STEPS, "period": "day", "target": 100})).json()
    assert (await client.get(G, headers=hb)).json() == [] and (await client.get(f"{G}/progress", headers=hb)).json() == []
    assert (await client.put(f"{G}/{g['id']}", headers=hb, json={"target": 1})).status_code == 404
    assert (await client.delete(f"{G}/{g['id']}", headers=hb)).status_code == 404
    assert len((await client.get(G, headers=ha)).json()) == 1


async def test_progress_day_week_virtual_and_history(client):
    u, h = await user_headers(client)
    today = datetime.now(UTC).astimezone(ZoneInfo("Europe/Zurich")).date()
    mon = today - timedelta(days=today.weekday())
    await seed_daily(u.id, STEPS, {today: 6000, today - timedelta(days=1): 12000, today - timedelta(days=3): 9000})
    await seed_daily(u.id, WEIGHT, {today: 79.0})
    await seed_workouts(u.id, [(today, "running", 12.5, 60, 700), (mon - timedelta(days=2), "running", 30, 120, 1000)])
    gd = (await client.post(G, headers=h, json={"metric": STEPS, "period": "day", "target": 10000})).json()
    gw = (await client.post(G, headers=h, json={"metric": "virtual:workout_distance_km", "period": "week", "target": 25})).json()
    gl = (await client.post(G, headers=h, json={"metric": WEIGHT, "period": "month", "target": 75, "comparison": "lte"})).json()
    prog = {p["id"]: p for p in (await client.get(f"{G}/progress", headers=h)).json()}
    d = prog[gd["id"]]
    assert d["current"]["value"] == 6000 and d["current"]["progress_pct"] == 60.0 and d["current"]["achieved"] is False
    assert len(d["history"]) == 14 and d["history"][-1]["period_start"] == (today - timedelta(days=1)).isoformat()
    assert d["history"][-1]["achieved"] is True and d["history"][-1]["value"] == 12000
    assert d["history"][-2]["has_data"] is False and d["history"][-2]["value"] is None  # kein Wert, nicht 0
    assert d["history"][-3]["value"] == 9000 and d["history"][-3]["progress_pct"] == 90.0
    w = prog[gw["id"]]
    assert w["current"]["value"] == 12.5 and w["current"]["progress_pct"] == 50.0 and w["unit"] == "km"
    assert w["history"][-1]["value"] == 30 and w["history"][-1]["achieved"] is True and len(w["history"]) == 8
    m = prog[gl["id"]]
    assert m["current"]["value"] == 79.0 and m["current"]["achieved"] is False and m["current"]["progress_pct"] == round(75 / 79 * 100, 1)
    assert m["comparison"] == "lte" and len(m["history"]) == 6


async def test_cascade_on_user_delete(client):
    u, h = await user_headers(client)
    await client.post(G, headers=h, json={"metric": STEPS, "period": "day", "target": 100})
    await client.post("/api/v1/reports", headers=h, json={"kind": "custom", "start": "2026-09-01", "end": "2026-09-07"})
    await client.put("/api/v1/reports/schedules", headers=h, json={"schedules": [{"kind": "weekly", "enabled": True}]})
    await client.put("/api/v1/notifications/settings", headers=h, json={"kinds": [{"kind": "trend", "enabled": False}]})
    await client.post("/api/v1/push/subscribe", headers=h, json={"endpoint": "https://push.example.test/x1", "keys": {"p256dh": "a", "auth": "b"}})
    async with session_maker()() as db:
        from health_api.notify.service import notify
        user = await load_user(u.id)
        await notify(db, user, "goal_achieved", "t", "b", dedupe_key="k1")
        await db.commit()
        models = (Goal, Report, ReportSchedule, NotificationSetting, PushSubscription, Notification, NotificationEvent)
        for m in models:
            assert await db.scalar(select(func.count()).select_from(m)) >= 1, m
        await db.delete(await db.get(User, u.id))
        await db.commit()
        for m in models:
            assert await db.scalar(select(func.count()).select_from(m)) == 0, m
