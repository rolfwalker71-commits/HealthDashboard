"""Check-up als Mitteilung: gebündelt, einmal am Tag, mit Wartezeit je Befund, ohne Messwerte."""
import random
from datetime import UTC, date, datetime, timedelta

from sqlalchemy import select

from health_api.db import session_maker
from health_api.models_notify import Notification, NotificationEvent
from health_api.notify import jobs

from .helpers_reports import HRV, RHR, seed_daily, user_headers

N = "/api/v1/notifications"
NOW = datetime(2026, 10, 9, 12, 0, tzinfo=UTC)  # 14:00 in Zürich
DAY = NOW.date()
SPO2 = "HKQuantityTypeIdentifierOxygenSaturation"


def span(first: int, last: int) -> list[date]:
    return [DAY - timedelta(days=i) for i in range(first, last + 1)]


def noisy(days, centre, spread, seed=1):
    rnd = random.Random(seed)
    return {d: centre + rnd.uniform(-spread, spread) for d in days}


async def strain(user_id):
    await seed_daily(user_id, RHR, noisy(span(8, 70), 55, 1) | {d: 66.0 for d in span(0, 6)})
    await seed_daily(user_id, HRV, noisy(span(8, 70), 55, 3, seed=2) | {d: 35.0 for d in span(0, 6)})


async def notes(client, h):
    return [x for x in (await client.get(N, headers=h)).json() if x["kind"] == "checkup"]


async def test_bundles_new_findings_once_per_day_without_values(client):
    u, h = await user_headers(client)
    await strain(u.id)
    await seed_daily(u.id, SPO2, {d: 0.90 for d in span(0, 5)})
    assert await jobs.run_checkup(NOW) == 1
    assert await jobs.run_checkup(NOW + timedelta(hours=2)) == 0  # höchstens eine Mitteilung je Tag
    n = (await notes(client, h))[0]
    assert n["title"] == "Check-up: neue Auffälligkeiten" and "2 neue Auffälligkeit" in n["body"]
    assert "Sauerstoffsättigung liegt unter dem Richtwert" in n["body"] and "Mehrere Erholungswerte weichen gleichzeitig ab" in n["body"]
    assert "Ärztin oder einem Arzt" in n["body"] and "keine medizinische Beurteilung" in n["body"]
    assert "66" not in n["body"] and "90" not in n["body"]  # keine Messwerte
    assert "ß" not in n["body"] + n["title"]
    assert set(n["data"]["ids"]) == {"ref:spo2", "pattern:recovery_strain"} and n["data"]["max_severity"] == "attention"


async def test_waits_until_morning_and_respects_settings(client):
    u, h = await user_headers(client)
    await strain(u.id)
    assert await jobs.run_checkup(NOW.replace(hour=5)) == 0  # 07:00 Ortszeit: zu früh, nichts verbraucht
    await client.put(f"{N}/settings", headers=h, json={"kinds": [{"kind": "checkup", "enabled": False, "push": False}]})
    assert await jobs.run_checkup(NOW) == 0
    assert await notes(client, h) == []
    await client.put(f"{N}/settings", headers=h, json={"kinds": [{"kind": "checkup", "enabled": True, "push": False}]})
    assert await jobs.run_checkup(NOW + timedelta(hours=1)) == 0  # der Tag ist verbraucht
    assert await jobs.run_checkup(NOW + timedelta(days=1)) == 1  # am nächsten Tag sind die Befunde noch neu
    assert len(await notes(client, h)) == 1


async def test_cooldown_per_finding_and_escalation(client):
    u, h = await user_headers(client)
    await strain(u.id)
    assert await jobs.run_checkup(NOW) == 1
    assert await jobs.run_checkup(NOW + timedelta(days=1)) == 0  # gleicher Befund, Wartezeit läuft
    async with session_maker()() as db:  # ältere Meldung (> 21 Tage bei «beachten»): wieder neu
        for e in (await db.scalars(select(NotificationEvent).where(NotificationEvent.key.like("checkup:pattern:%")))).all():
            await db.delete(e)
        db.add(NotificationEvent(user_id=u.id, key=f"checkup:pattern:recovery_strain:notice:{(DAY - timedelta(days=22)).isoformat()}"))
        await db.commit()
    assert await jobs.run_checkup(NOW + timedelta(days=2)) == 1
    assert len(await notes(client, h)) == 2


async def test_escalation_is_reported_without_waiting_for_the_cooldown(client):
    u, h = await user_headers(client)
    await seed_daily(u.id, SPO2, {d: 0.93 for d in span(1, 5)})  # knapp unter 94 %: «beachten»
    assert await jobs.run_checkup(NOW) == 1
    assert (await notes(client, h))[0]["data"]["max_severity"] == "notice"
    assert await jobs.run_checkup(NOW + timedelta(days=1)) == 0  # unverändert: Wartezeit
    await seed_daily(u.id, SPO2, {DAY + timedelta(days=1): 0.85})  # Schnitt fällt unter 92 %: «genauer ansehen»
    assert await jobs.run_checkup(NOW + timedelta(days=1, hours=1)) == 1  # neuer Schweregrad, keine Wartezeit
    assert await jobs.run_checkup(NOW + timedelta(days=1, hours=2)) == 0  # danach heute nichts mehr
    assert [n["data"]["max_severity"] for n in await notes(client, h)] == ["attention", "notice"]


async def test_single_trends_are_left_to_the_trend_job(client):
    u, h = await user_headers(client)
    await seed_daily(u.id, RHR, noisy(span(8, 70), 55, 1) | {d: 66.0 for d in span(0, 6)})  # nur Ruhepuls: kein Muster
    assert await jobs.run_checkup(NOW) == 0
    assert await notes(client, h) == []


async def test_english_text_and_push_text_without_values(client, monkeypatch):
    u, h = await user_headers(client, locale="en")
    await strain(u.id)
    assert await jobs.run_checkup(NOW) == 1
    n = (await notes(client, h))[0]
    assert n["title"] == "Check-up: new findings" and "Several recovery values deviate" in n["body"]
    from health_api.notify.texts import nt
    assert nt("en", "push.checkup") == "Your check-up has new findings." and nt("de", "push.checkup")
    async with session_maker()() as db:
        assert len((await db.scalars(select(Notification).where(Notification.kind == "checkup"))).all()) == 1


async def test_checkup_is_a_notification_kind(client):
    _, h = await user_headers(client)
    kinds = [k["kind"] for k in (await client.get(f"{N}/settings", headers=h)).json()["kinds"]]
    assert "checkup" in kinds
