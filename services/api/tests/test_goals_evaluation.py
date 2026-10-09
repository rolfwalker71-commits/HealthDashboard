from datetime import UTC, date, datetime, timedelta

from sqlalchemy import select

from health_api.db import session_maker
from health_api.models import DailyAggregate
from health_api.models_notify import Goal
from health_api.notify import jobs

from .helpers_reports import STEPS, WEIGHT, seed_daily, user_headers

G = "/api/v1/goals"
N = "/api/v1/notifications"
NOW = datetime(2026, 10, 7, 12, 0, tzinfo=UTC)  # Mittwoch
MON = date(2026, 10, 5)


async def notes(client, h, kind=None):
    return [n for n in (await client.get(N, headers=h)).json() if kind is None or n["kind"] == kind]


async def set_steps(uid, day, value):
    async with session_maker()() as db:
        row = await db.scalar(select(DailyAggregate).where(DailyAggregate.user_id == uid, DailyAggregate.type == STEPS, DailyAggregate.day == day))
        if row is None:
            await seed_daily(uid, STEPS, {day: value})
            return
        row.sum = row.avg = row.min = row.max = value
        await db.commit()


async def weekly_goal(client, h, target=10000, **kw):
    r = await client.post(G, headers=h, json={"metric": STEPS, "period": "week", "target": target, **kw})
    assert r.status_code == 201
    return r.json()


async def test_progress_levels_once_per_period_then_achieved_once(client):
    u, h = await user_headers(client)
    g = await weekly_goal(client, h)
    assert await jobs.run_goal_evaluation(NOW) == 0  # keine Daten
    await set_steps(u.id, MON, 3000)
    assert await jobs.run_goal_evaluation(NOW) == 0  # 30 %
    await set_steps(u.id, MON + timedelta(days=1), 2500)  # 55 %
    assert await jobs.run_goal_evaluation(NOW) == 1
    assert await jobs.run_goal_evaluation(NOW) == 0  # 50 % nur einmal je Periode
    p = (await notes(client, h, "goal_progress"))[0]
    assert "50 %" in p["body"] and "Schritte" in p["body"] and p["data"]["level"] == 50 and p["data"]["goal_id"] == g["id"]
    await set_steps(u.id, MON + timedelta(days=2), 2600)  # 81 %
    assert await jobs.run_goal_evaluation(NOW) == 1
    assert (await notes(client, h, "goal_progress"))[0]["data"]["level"] == 80
    assert await jobs.run_goal_evaluation(NOW) == 0
    await set_steps(u.id, MON + timedelta(days=3), 3000)  # 111 %: erreicht
    assert await jobs.run_goal_evaluation(NOW) == 1
    ach = await notes(client, h, "goal_achieved")
    assert len(ach) == 1 and "erreicht" in ach[0]["body"]
    await set_steps(u.id, MON + timedelta(days=4), 9999)  # weitere Daten: keine zweite Meldung
    for _ in range(3):
        assert await jobs.run_goal_evaluation(NOW + timedelta(hours=5)) == 0
    assert len(await notes(client, h, "goal_achieved")) == 1 and len(await notes(client, h, "goal_progress")) == 2
    # deleting the notification does not trigger a repeat in the same period
    await client.delete(f"{N}/{ach[0]['id']}", headers=h)
    assert await jobs.run_goal_evaluation(NOW) == 0
    # neue Periode: wieder eine Meldung möglich
    nxt = NOW + timedelta(days=7)
    await set_steps(u.id, MON + timedelta(days=7), 12000)
    assert await jobs.run_goal_evaluation(nxt) == 1
    assert len(await notes(client, h, "goal_achieved")) == 1


async def test_jump_over_levels_sends_only_highest(client):
    u, h = await user_headers(client)
    await weekly_goal(client, h)
    await set_steps(u.id, MON, 8500)
    assert await jobs.run_goal_evaluation(NOW) == 1
    assert [n["data"]["level"] for n in await notes(client, h, "goal_progress")] == [80]
    assert await jobs.run_goal_evaluation(NOW) == 0  # 50 % wird nicht nachgeliefert


async def test_settings_are_respected(client):
    u, h = await user_headers(client)
    await weekly_goal(client, h)
    await client.put(f"{N}/settings", headers=h, json={"kinds": [{"kind": "goal_progress", "enabled": False, "push": False}]})
    await set_steps(u.id, MON, 6000)
    assert await jobs.run_goal_evaluation(NOW) == 0 and await notes(client, h) == []
    await set_steps(u.id, MON + timedelta(days=1), 6000)  # erreicht: goal_achieved ist an
    assert await jobs.run_goal_evaluation(NOW) == 1
    assert [n["kind"] for n in await notes(client, h)] == ["goal_achieved"]
    await client.put(f"{N}/settings", headers=h, json={"kinds": [{"kind": "goal_achieved", "enabled": False, "push": False}]})
    await set_steps(u.id, MON + timedelta(days=7), 20000)
    assert await jobs.run_goal_evaluation(NOW + timedelta(days=7)) == 0


async def test_disabled_goal_is_ignored(client):
    u, h = await user_headers(client)
    await weekly_goal(client, h, enabled=False)
    await set_steps(u.id, MON, 99999)
    assert await jobs.run_goal_evaluation(NOW) == 0


async def test_lte_goal_is_decided_after_period_end(client):
    u, h = await user_headers(client)
    async with session_maker()() as db:
        g = Goal(user_id=u.id, metric=WEIGHT, period="week", target=80, comparison="lte", created_at=NOW - timedelta(days=30))
        db.add(g)
        await db.commit()
    await seed_daily(u.id, WEIGHT, {MON - timedelta(days=3): 79.0, MON: 79.5})
    # Mittwoch 07.10.: nur die abgeschlossene Vorwoche (Ø 79.0 <= 80) ist entschieden, die laufende Woche noch nicht
    assert await jobs.run_goal_evaluation(NOW) == 1
    assert (await notes(client, h, "goal_achieved"))[0]["data"]["period_start"] == "2026-09-28"
    assert await jobs.run_goal_evaluation(NOW) == 0
    # Folgewoche: jetzt ist die Woche ab 05.10. (Ø 79.5 <= 80) abgeschlossen und wird genau einmal gemeldet
    assert await jobs.run_goal_evaluation(NOW + timedelta(days=7)) == 1
    assert await jobs.run_goal_evaluation(NOW + timedelta(days=7)) == 0
    assert len(await notes(client, h, "goal_achieved")) == 2


async def test_new_goal_does_not_claim_old_period(client):
    u, h = await user_headers(client)
    await seed_daily(u.id, STEPS, {MON - timedelta(days=2): 50000})
    await weekly_goal(client, h)  # created_at = jetzt (real), also nach der Vorperiode
    assert await jobs.run_goal_evaluation(NOW) == 0


async def test_missed_report_of_previous_period_is_caught_up(client):
    u, h = await user_headers(client)
    async with session_maker()() as db:
        db.add(Goal(user_id=u.id, metric=STEPS, period="week", target=10000, comparison="gte", created_at=NOW - timedelta(days=40)))
        await db.commit()
    await seed_daily(u.id, STEPS, {MON - timedelta(days=3): 12000})
    assert await jobs.run_goal_evaluation(NOW) == 1
    assert len(await notes(client, h, "goal_achieved")) == 1
