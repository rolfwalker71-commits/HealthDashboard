from datetime import UTC, datetime
from zoneinfo import ZoneInfo

from sqlalchemy import func, select

from health_api.db import session_maker
from health_api.models_notify import Notification
from health_api.models_reports import Report
from health_api.notify import jobs
from health_api.reporting.service import due_period

from .helpers_reports import STEPS, seed_daily, user_headers

API = "/api/v1/reports"
ZH = ZoneInfo("Europe/Zurich")


async def count(model, **where):
    async with session_maker()() as db:
        q = select(func.count()).select_from(model)
        for k, v in where.items():
            q = q.where(getattr(model, k) == v)
        return await db.scalar(q)


async def enable(client, h, weekly=True, monthly=False, ai=False):
    r = await client.put(f"{API}/schedules", headers=h, json={"schedules": [
        {"kind": "weekly", "enabled": weekly, "include_ai": ai}, {"kind": "monthly", "enabled": monthly, "include_ai": False}]})
    assert r.status_code == 200, r.text
    return r.json()


def test_due_period_windows():
    mon = lambda h, m=0: datetime(2026, 10, 5, h, m, tzinfo=ZH)  # noqa: E731
    assert due_period("weekly", mon(3, 59)) is None  # vor 04:00
    assert due_period("weekly", mon(4)) is not None
    assert due_period("weekly", datetime(2026, 10, 6, 20, 0, tzinfo=ZH)) is not None  # Dienstag: Nachholen nach Ausfall
    assert due_period("weekly", datetime(2026, 10, 7, 4, 0, tzinfo=ZH)) is None  # Mittwoch: zu spät
    assert due_period("monthly", datetime(2026, 11, 1, 5, 0, tzinfo=ZH)) == (datetime(2026, 10, 1).date(), datetime(2026, 10, 31).date())
    assert due_period("monthly", datetime(2026, 11, 10, 5, 0, tzinfo=ZH)) is None


async def test_schedule_defaults_and_update(client):
    _, h = await user_headers(client)
    s = (await client.get(f"{API}/schedules", headers=h)).json()["schedules"]
    assert [(x["kind"], x["enabled"], x["include_ai"]) for x in s] == [("weekly", False, False), ("monthly", False, False)]
    out = await enable(client, h, weekly=True, monthly=True, ai=True)
    assert [(x["kind"], x["enabled"], x["include_ai"]) for x in out["schedules"]] == [("weekly", True, True), ("monthly", True, False)]
    again = (await client.get(f"{API}/schedules", headers=h)).json()["schedules"]
    assert again[0]["enabled"] is True
    assert (await client.put(f"{API}/schedules", headers=h, json={"schedules": [{"kind": "daily", "enabled": True}]})).status_code == 422


async def test_weekly_report_is_created_once_and_notifies(client):
    u, h = await user_headers(client)
    await seed_daily(u.id, STEPS, {datetime(2026, 10, 1).date(): 5000})
    await enable(client, h)
    now = datetime(2026, 10, 5, 6, 0, tzinfo=ZH)
    assert await jobs.run_scheduled_reports(now) == 1
    assert await jobs.run_scheduled_reports(now) == 0  # idempotent
    assert await jobs.run_scheduled_reports(datetime(2026, 10, 6, 12, 0, tzinfo=ZH)) == 0
    assert await count(Report, user_id=u.id) == 1
    rep = (await client.get(API, headers=h)).json()
    assert len(rep) == 1 and rep[0]["automatic"] is True and rep[0]["period_start"] == "2026-09-28" and rep[0]["period_end"] == "2026-10-04"
    notes = (await client.get("/api/v1/notifications", headers=h)).json()
    assert len(notes) == 1 and notes[0]["kind"] == "report_ready" and notes[0]["data"]["report_id"] == rep[0]["id"]
    assert notes[0]["body"] == "Dein Wochenbericht ist fertig."
    sch = (await client.get(f"{API}/schedules", headers=h)).json()["schedules"][0]
    assert sch["last_run_at"] is not None
    # eine Woche später folgt der nächste Bericht
    assert await jobs.run_scheduled_reports(datetime(2026, 10, 12, 6, 0, tzinfo=ZH)) == 1
    assert await count(Report, user_id=u.id) == 2


async def test_monthly_and_disabled_and_not_yet_due(client):
    u, h = await user_headers(client)
    await enable(client, h, weekly=False, monthly=True)
    assert await jobs.run_scheduled_reports(datetime(2026, 11, 1, 3, 0, tzinfo=ZH)) == 0  # noch nicht 04:00
    assert await jobs.run_scheduled_reports(datetime(2026, 10, 5, 6, 0, tzinfo=ZH)) == 0  # kein Monatswechsel
    assert await jobs.run_scheduled_reports(datetime(2026, 11, 1, 5, 0, tzinfo=ZH)) == 1
    r = (await client.get(API, headers=h)).json()[0]
    assert r["kind"] == "monthly" and (r["period_start"], r["period_end"]) == ("2026-10-01", "2026-10-31")
    assert (await client.get("/api/v1/notifications", headers=h)).json()[0]["body"] == "Dein Monatsbericht ist fertig."
    await enable(client, h, weekly=False, monthly=False)
    assert await jobs.run_scheduled_reports(datetime(2026, 12, 1, 5, 0, tzinfo=ZH)) == 0


async def test_schedule_follows_user_timezone(client):
    u, h = await user_headers(client, timezone="America/New_York")
    await enable(client, h)
    # Montag 06:00 in Zürich = Montag 00:00 in New York: dort noch nicht fällig
    assert await jobs.run_scheduled_reports(datetime(2026, 10, 5, 4, 0, tzinfo=UTC)) == 0
    assert await jobs.run_scheduled_reports(datetime(2026, 10, 5, 8, 30, tzinfo=UTC)) == 1  # 04:30 EDT: fällig
    assert await count(Report, user_id=u.id) == 1


async def test_report_ready_respects_notification_settings(client):
    u, h = await user_headers(client)
    await enable(client, h)
    r = await client.put("/api/v1/notifications/settings", headers=h, json={"kinds": [{"kind": "report_ready", "enabled": False, "push": True}]})
    assert r.status_code == 200
    assert await jobs.run_scheduled_reports(datetime(2026, 10, 5, 6, 0, tzinfo=ZH)) == 1
    assert await count(Report, user_id=u.id) == 1  # Bericht entsteht trotzdem
    assert await count(Notification, user_id=u.id) == 0


async def test_scheduled_report_uses_english_texts(client):
    u, h = await user_headers(client, locale="en")
    await enable(client, h)
    await jobs.run_scheduled_reports(datetime(2026, 10, 5, 6, 0, tzinfo=ZH))
    assert (await client.get(API, headers=h)).json()[0]["title"].startswith("Weekly report")
    assert (await client.get("/api/v1/notifications", headers=h)).json()[0]["body"] == "Your weekly report is ready."


async def test_worker_registers_jobs():
    from health_api import worker
    names = {f.__name__ for f in worker.WorkerSettings.functions}
    assert {"cleanup_expired", "scheduled_reports", "evaluate_goals", "check_sync_problems", "check_trends", "cleanup_notifications"} <= names
    assert len(worker.WorkerSettings.cron_jobs) >= 6
