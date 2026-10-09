import json
from datetime import UTC, date, datetime, timedelta

import pytest

from health_api.db import session_maker
from health_api.reporting.data import trends
from health_api.reporting.periods import PeriodError, last_full_month, last_full_week, local_today, resolve_period
from health_api.reporting.service import create_report

from .helpers_reports import (
    RHR, STEPS, WEIGHT, load_user, seed_daily, seed_rings, seed_sleep, seed_sync, seed_workouts, user_headers,
)

D = lambda d: date(2026, 9, 28) + timedelta(days=d)  # noqa: E731  Montag 28.09.2026
API = "/api/v1/reports"


def test_last_full_week_and_month():
    assert last_full_week(date(2026, 10, 7)) == (date(2026, 9, 28), date(2026, 10, 4))
    assert last_full_week(date(2026, 10, 5)) == (date(2026, 9, 28), date(2026, 10, 4))  # Montag
    assert last_full_week(date(2026, 10, 11)) == (date(2026, 9, 28), date(2026, 10, 4))  # Sonntag: laufende Woche zählt nicht
    assert last_full_month(date(2026, 1, 15)) == (date(2025, 12, 1), date(2025, 12, 31))
    assert last_full_month(date(2026, 3, 1)) == (date(2026, 2, 1), date(2026, 2, 28))


def test_period_uses_user_timezone():
    from zoneinfo import ZoneInfo
    now = datetime(2026, 10, 4, 23, 30, tzinfo=UTC)  # in Zürich bereits Montag 05.10. 01:30
    assert local_today(ZoneInfo("Europe/Zurich"), now) == date(2026, 10, 5)
    assert last_full_week(local_today(ZoneInfo("Europe/Zurich"), now)) == (date(2026, 9, 28), date(2026, 10, 4))
    assert last_full_week(local_today(ZoneInfo("UTC"), now)) == (date(2026, 9, 21), date(2026, 9, 27))


def test_custom_period_rules():
    today = date(2026, 10, 9)
    assert resolve_period("custom", date(2026, 1, 1), date(2026, 2, 1), today) == (date(2026, 1, 1), date(2026, 2, 1))
    for args, code in [((None, None), "missing"), ((date(2026, 2, 1), date(2026, 1, 1)), "order"),
                       ((date(2024, 12, 1), date(2026, 2, 1)), "too_long"), ((date(2026, 10, 1), date(2026, 10, 20)), "future")]:
        with pytest.raises(PeriodError, match=code):
            resolve_period("custom", *args, today)
    # genau 400 Tage sind erlaubt, 401 nicht
    assert resolve_period("custom", today - timedelta(days=399), today, today)
    with pytest.raises(PeriodError):
        resolve_period("custom", today - timedelta(days=400), today, today)


def test_trend_direction_and_missing_previous():
    cur = dict(steps=dict(avg_per_day=2500.0), active_energy=dict(avg_per_day=None), resting_hr=dict(mean=61.0), hrv=dict(mean=None),
               weight=dict(mean=None), sleep=dict(avg_asleep_h=None), workouts=dict(total=dict(count=0)))
    prev = dict(steps=dict(avg_per_day=2000.0), active_energy=dict(avg_per_day=100.0), resting_hr=dict(mean=61.0), hrv=dict(mean=40.0),
                weight=dict(mean=None), sleep=dict(avg_asleep_h=None), workouts=dict(total=dict(count=0)))
    t = {x["metric"]: x for x in trends(cur, prev)}
    assert t["steps"]["change_pct"] == 25.0 and t["steps"]["direction"] == "up"
    assert t["resting_hr"]["change_pct"] == 0.0 and t["resting_hr"]["direction"] == "flat"
    assert t["active_energy"]["change_pct"] is None and t["active_energy"]["current"] is None  # fehlend, nicht 0
    assert t["hrv"]["direction"] is None


async def seed_week(uid):
    # Berichtswoche 28.09.–04.10.2026: Schritte nur an 4 von 7 Tagen
    await seed_daily(uid, STEPS, {D(0): 1000, D(1): 2000, D(2): 3000, D(4): 4000})
    await seed_daily(uid, STEPS, {D(-7): 1500, D(-6): 2500})  # Vorwoche: Ø 2000
    await seed_daily(uid, RHR, {D(0): 60, D(3): 62, D(-7): 61})
    await seed_daily(uid, WEIGHT, {D(0): 80.0, D(6): 79.0})
    await seed_sleep(uid, {D(1): 7.0, D(2): 8.0, D(3): 6.0})
    await seed_workouts(uid, [(D(1), "running", 10, 50, 600), (D(3), "running", 5, 30, 300), (D(5), "cycling", 40, 90, 800),
                              (D(-3), "running", 8, 40, 500)])
    await seed_rings(uid, [(D(0), 600, 35, 12), (D(1), 400, 40, 12), (D(2), 550, 10, 5)])
    await seed_sync(uid, datetime(2026, 10, 4, 21, 15, tzinfo=UTC))


async def test_report_data_known_values(client):
    u, _ = await user_headers(client)
    await seed_week(u.id)
    async with session_maker()() as db:
        user = await load_user(u.id)
        r = await create_report(db, user, "weekly", today=date(2026, 10, 7))
        await db.commit()
    d = r.data
    assert (r.period_start, r.period_end) == (date(2026, 9, 28), date(2026, 10, 4))
    steps = d["metrics"]["steps"]
    assert steps["total"] == 10000 and steps["avg_per_day"] == 2500
    assert steps["days_with_data"] == 4 and steps["missing_days"] == 3
    assert steps["missing_dates"] == [D(3).isoformat(), D(5).isoformat(), D(6).isoformat()]
    assert [x[0] for x in steps["daily"]] == [D(0).isoformat(), D(1).isoformat(), D(2).isoformat(), D(4).isoformat()]  # keine Nullen
    assert d["metrics"]["resting_hr"]["mean"] == 61 and d["metrics"]["resting_hr"]["days_with_data"] == 2
    w = d["metrics"]["weight"]
    assert (w["first"], w["last"], w["change"]) == (80.0, 79.0, -1.0)
    sl = d["metrics"]["sleep"]
    assert sl["nights"] == 3 and sl["avg_asleep_h"] == 7.0 and sl["missing_days"] == 4
    wk = d["metrics"]["workouts"]
    assert wk["total"]["count"] == 3 and wk["total"]["distance_km"] == 55 and wk["total"]["energy_kcal"] == 1700
    running = next(s for s in wk["by_sport"] if s["activity"] == "running")
    assert (running["count"], running["distance_km"], running["duration_min"], running["energy_kcal"]) == (2, 15, 80, 900)
    rg = d["metrics"]["rings"]
    assert (rg["days_with_data"], rg["move_days"], rg["exercise_days"], rg["stand_days"], rg["all_days"]) == (3, 2, 2, 2, 1)
    tr = {x["metric"]: x for x in d["trends"]}
    assert tr["steps"]["previous"] == 2000 and tr["steps"]["change_pct"] == 25.0 and tr["steps"]["direction"] == "up"
    assert tr["resting_hr"]["change_pct"] == 0.0
    assert tr["hrv"]["current"] is None
    miss = {m["metric"]: m for m in d["missing"]}
    assert miss["hrv"]["no_data"] is True and miss["steps"]["missing_days"] == 3 and "workouts" not in miss
    assert d["data_as_of"].startswith("2026-10-04T21:15")
    assert r.data_as_of is not None
    # keine GPS-Koordinaten, kein Benutzername im Berichtsinhalt
    def keys(o):
        if isinstance(o, dict):
            for k, v in o.items():
                yield str(k).lower()
                yield from keys(v)
        elif isinstance(o, list):
            for v in o:
                yield from keys(v)
    assert not {"lat", "lon", "latitude", "longitude", "coordinates", "route", "points", "name", "user"} & set(keys(d))
    assert "Wälti" not in json.dumps(d)


async def test_monthly_previous_period_is_previous_month(client):
    u, _ = await user_headers(client)
    await seed_daily(u.id, STEPS, {date(2026, 9, 10): 3000, date(2026, 8, 10): 1500})
    async with session_maker()() as db:
        r = await create_report(db, await load_user(u.id), "monthly", today=date(2026, 10, 2))
        await db.commit()
    assert (r.period_start, r.period_end) == (date(2026, 9, 1), date(2026, 9, 30))
    assert r.data["previous_period"] == dict(start="2026-08-01", end="2026-08-31")
    assert r.data["trends"][0]["change_pct"] == 100.0


async def test_report_without_any_data(client):
    u, h = await user_headers(client)
    r = await client.post(API, headers=h, json={"kind": "custom", "start": "2026-09-01", "end": "2026-09-07"})
    assert r.status_code == 201, r.text
    d = r.json()["data"]
    assert d["metrics"]["steps"]["total"] is None and d["metrics"]["steps"]["missing_days"] == 7
    assert all(m["no_data"] for m in d["missing"])
    assert d["data_as_of"] is None


async def test_api_create_list_read_delete_and_validation(client):
    _, h = await user_headers(client)
    r = await client.post(API, headers=h, json={"kind": "custom", "start": "2026-09-01", "end": "2026-09-30"})
    assert r.status_code == 201
    rep = r.json()
    assert rep["title"] == "Bericht 01.09.2026 – 30.09.2026" and rep["kind"] == "custom" and rep["automatic"] is False
    lst = (await client.get(API, headers=h)).json()
    assert [x["id"] for x in lst] == [rep["id"]] and "data" not in lst[0]
    assert (await client.get(f"{API}/{rep['id']}", headers=h)).json()["data"]["period"]["days"] == 30
    for body, text in [({"kind": "custom"}, "Start und Ende"), ({"kind": "custom", "start": "2026-02-01", "end": "2026-01-01"}, "Ende"),
                       ({"kind": "custom", "start": "2024-01-01", "end": "2026-09-01"}, "400"),
                       ({"kind": "custom", "start": (date.today() - timedelta(days=10)).isoformat(), "end": (date.today() + timedelta(days=2)).isoformat()}, "Zukunft")]:
        e = await client.post(API, headers=h, json=body)
        assert e.status_code == 422 and text in e.json()["detail"], e.text
    assert (await client.post(API, headers=h, json={"kind": "yearly"})).status_code == 422
    assert (await client.delete(f"{API}/{rep['id']}", headers=h)).status_code == 204
    assert (await client.get(f"{API}/{rep['id']}", headers=h)).status_code == 404
    assert (await client.get(API)).status_code == 401


async def test_weekly_and_monthly_via_api(client):
    _, h = await user_headers(client)
    w = (await client.post(API, headers=h, json={"kind": "weekly"})).json()
    ps, pe = date.fromisoformat(w["period_start"]), date.fromisoformat(w["period_end"])
    assert ps.weekday() == 0 and (pe - ps).days == 6 and pe < date.today() + timedelta(days=1)
    m = (await client.post(API, headers=h, json={"kind": "monthly"})).json()
    assert m["period_start"].endswith("-01") and date.fromisoformat(m["period_end"]) < date.today()


async def test_tenant_isolation(client):
    _, ha = await user_headers(client, "a@example.com")
    _, hb = await user_headers(client, "b@example.com")
    rep = (await client.post(API, headers=ha, json={"kind": "custom", "start": "2026-09-01", "end": "2026-09-07"})).json()
    assert (await client.get(API, headers=hb)).json() == []
    for suffix in ("", "/pdf", "/csv", "/json"):
        assert (await client.get(f"{API}/{rep['id']}{suffix}", headers=hb)).status_code == 404
    assert (await client.delete(f"{API}/{rep['id']}", headers=hb)).status_code == 404
    assert (await client.get(f"{API}/{rep['id']}/pdf", headers=ha)).status_code == 200
