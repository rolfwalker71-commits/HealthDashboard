from datetime import UTC, date, datetime, timedelta

from sqlalchemy import select

from health_api.db import session_maker
from health_api.models import SyncError
from health_api.models_notify import Notification
from health_api.notify import jobs
from health_api.notify.watch import trend_signal

from .helpers_reports import HRV, RHR, WEIGHT, load_user, seed_daily, seed_sync, user_headers

N = "/api/v1/notifications"
NOW = datetime(2026, 10, 9, 12, 0, tzinfo=UTC)


async def notes(client, h, kind=None):
    r = (await client.get(N, headers=h)).json()
    return [x for x in r if kind is None or x["kind"] == kind]


async def test_sync_problem_after_48h_once_per_day(client):
    u, h = await user_headers(client)
    await seed_sync(u.id, NOW - timedelta(hours=49))
    assert await jobs.run_sync_check(NOW) == 1
    assert await jobs.run_sync_check(NOW + timedelta(hours=3)) == 0  # höchstens 1x/Tag
    got = await notes(client, h, "sync_problem")
    assert len(got) == 1 and "48 Stunden" in got[0]["body"]
    assert await jobs.run_sync_check(NOW + timedelta(days=1)) == 1  # nächster Tag: erneut
    assert len(await notes(client, h, "sync_problem")) == 2


async def test_no_sync_problem_when_recent_unused_or_revoked(client):
    a, ha = await user_headers(client, "a@example.com")
    b, hb = await user_headers(client, "b@example.com")
    c, hc = await user_headers(client, "c@example.com")
    await user_headers(client, "d@example.com")  # nie synchronisiert: kein «zuvor aktives Gerät»
    await seed_sync(a.id, NOW - timedelta(hours=47))
    await seed_sync(b.id, NOW - timedelta(days=10), revoked=True)
    await seed_sync(c.id, NOW - timedelta(days=10))
    await seed_sync(c.id, NOW - timedelta(hours=2))  # zweites Gerät synchronisiert aktuell
    assert await jobs.run_sync_check(NOW) == 0
    assert await notes(client, ha) == [] and await notes(client, hb) == [] and await notes(client, hc) == []


async def test_import_error_notification(client):
    u, h = await user_headers(client)
    async with session_maker()() as db:
        db.add(SyncError(user_id=u.id, data_type="x", message="Zeitüberschreitung", occurred_at=NOW - timedelta(hours=2)))
        db.add(SyncError(user_id=u.id, data_type="y", message="Fehler", occurred_at=NOW - timedelta(days=5)))  # zu alt
        await db.commit()
    assert await jobs.run_sync_check(NOW) == 1
    assert await jobs.run_sync_check(NOW) == 0
    n = (await notes(client, h, "import_error"))[0]
    assert n["data"] == {"count": 1} and "Zeitüberschreitung" not in n["body"]


async def test_sync_notifications_respect_settings(client):
    u, h = await user_headers(client)
    await seed_sync(u.id, NOW - timedelta(days=3))
    await client.put(f"{N}/settings", headers=h, json={"kinds": [{"kind": "sync_problem", "enabled": False, "push": False}]})
    assert await jobs.run_sync_check(NOW) == 0
    assert await notes(client, h) == []


def series(today, base=61.0, recent=61.0, days=97, amplitude=1.0):
    out = {}
    for i in range(days):
        d = today - timedelta(days=i)
        out[d] = (recent if i < 7 else base) + (amplitude if i % 2 else -amplitude)
    return out


def test_trend_signal_thresholds():
    today = date(2026, 10, 9)
    assert trend_signal(series(today), today) is None  # stabil
    up = trend_signal(series(today, recent=65.0), today)  # Basis 61 ± 1 (SD 1), jetzt 65 = +4 SD
    assert up and up["direction"] == "up" and up["z"] > 2
    assert trend_signal(series(today, recent=57.0), today)["direction"] == "down"
    assert trend_signal(series(today, recent=62.5), today) is None  # +1,5 SD: unter der Schwelle
    s = series(today, recent=65.0)
    for i in range(3, 7):
        del s[today - timedelta(days=i)]  # nur 3 Tage in der Woche
    assert trend_signal(s, today) is None
    assert trend_signal(series(today, recent=65.0, days=20), today) is None  # zu wenig Basisdaten
    assert trend_signal(series(today, recent=65.0, amplitude=0.0), today) is None  # keine Streuung -> nicht beurteilbar
    # sehr kleine, aber > 2 SD grosse Abweichung wird ignoriert (< 2 % des Mittelwerts)
    assert trend_signal(series(today, base=1000.0, recent=1001.0, amplitude=0.1), today) is None


async def test_trend_notification_neutral_and_weekly_limit(client):
    u, h = await user_headers(client)
    today = NOW.date()
    await seed_daily(u.id, RHR, series(today, recent=68.0))
    await seed_daily(u.id, HRV, series(today, base=50, recent=50))
    assert await jobs.run_trend_check(NOW) == 1
    assert await jobs.run_trend_check(NOW + timedelta(days=1)) == 0  # höchstens 1x/Woche je Kennzahl
    n = (await notes(client, h, "trend"))[0]
    assert n["data"] == {"metric": "resting_hr", "direction": "up"}
    assert "ungewöhnlich hoch" in n["body"] and "keine medizinische Beurteilung" in n["body"] and "rein statistische" in n["body"]
    assert "68" not in n["body"] and "61" not in n["body"]  # keine Messwerte
    for word in ("Alarm", "Notfall", "dringend", "gefährlich", "Arzt"):
        assert word.lower() not in (n["body"] + n["title"]).lower()
    # nach 8 Tagen wieder möglich
    assert await jobs.run_trend_check(NOW + timedelta(days=8)) == 0  # Daten reichen dann nicht mehr bis heute (Tage ohne Daten)
    await seed_daily(u.id, WEIGHT, series(today + timedelta(days=8), base=80, recent=84, amplitude=0.5))
    assert await jobs.run_trend_check(NOW + timedelta(days=8)) == 1


async def test_trend_respects_settings_and_english(client):
    u, h = await user_headers(client, locale="en")
    today = NOW.date()
    await seed_daily(u.id, RHR, series(today, recent=55.0))
    await client.put(f"{N}/settings", headers=h, json={"kinds": [{"kind": "trend", "enabled": False, "push": False}]})
    assert await jobs.run_trend_check(NOW) == 0
    await client.put(f"{N}/settings", headers=h, json={"kinds": [{"kind": "trend", "enabled": True, "push": False}]})
    assert await jobs.run_trend_check(NOW + timedelta(days=0, hours=1)) == 0  # Anlass wurde bereits verbraucht (nicht nachträglich)
    async with session_maker()() as db:
        assert (await db.scalars(select(Notification))).all() == []
    assert (await load_user(u.id)).locale == "en"


async def test_notification_cleanup(client):
    u, h = await user_headers(client)
    async with session_maker()() as db:
        old = NOW - timedelta(days=100)
        db.add_all([Notification(user_id=u.id, kind="trend", title="alt gelesen", body="", created_at=old, read_at=old),
                    Notification(user_id=u.id, kind="trend", title="alt ungelesen", body="", created_at=old),
                    Notification(user_id=u.id, kind="trend", title="sehr alt", body="", created_at=NOW - timedelta(days=400)),
                    Notification(user_id=u.id, kind="trend", title="neu", body="", created_at=NOW, read_at=NOW)])
        await db.commit()
    out = await jobs.run_notification_cleanup(NOW)
    assert out["read"] == 1 and out["old"] == 1
    assert {n["title"] for n in await notes(client, h)} == {"alt ungelesen", "neu"}
