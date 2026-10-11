import uuid

from sqlalchemy import select

from health_api.db import session_maker
from health_api.models import AuditEvent
from health_api.models_notify import Notification
from health_api.notify.service import notify

from .helpers_reports import load_user, user_headers

N = "/api/v1/notifications"


async def add(uid, kind="trend", title="T", body="B", **kw):
    async with session_maker()() as db:
        user = await load_user(uid)
        n = await notify(db, user, kind, title, body, **kw)
        await db.commit()
        return n


async def test_settings_default_and_update(client):
    _, h = await user_headers(client)
    s = (await client.get(f"{N}/settings", headers=h)).json()
    kinds = {k["kind"]: k for k in s["kinds"]}
    assert set(kinds) == {"sync_problem", "import_error", "report_ready", "goal_progress", "goal_achieved", "trend", "admin_message", "weekly_summary", "checkup", "checkup_report"}
    assert all(k["enabled"] for n, k in kinds.items() if n != "checkup_report") and s["subscriptions"] == 0
    assert kinds["checkup_report"]["enabled"] is False  # KI-Bericht ist Opt-in
    out = (await client.put(f"{N}/settings", headers=h, json={"kinds": [{"kind": "trend", "enabled": False, "push": False}]})).json()
    t = next(k for k in out["kinds"] if k["kind"] == "trend")
    assert t == {"kind": "trend", "enabled": False, "push": False}
    assert next(k for k in out["kinds"] if k["kind"] == "goal_progress")["enabled"] is True
    assert (await client.put(f"{N}/settings", headers=h, json={"kinds": [{"kind": "spam", "enabled": False}]})).status_code == 422


async def test_disabled_kind_is_not_created(client):
    u, h = await user_headers(client)
    await client.put(f"{N}/settings", headers=h, json={"kinds": [{"kind": "trend", "enabled": False, "push": True}]})
    assert await add(u.id, "trend") is None
    assert await add(u.id, "goal_achieved") is not None
    assert [n["kind"] for n in (await client.get(N, headers=h)).json()] == ["goal_achieved"]


async def test_list_read_unread_delete(client):
    u, h = await user_headers(client)
    ids = [(await add(u.id, "trend", f"T{i}")).id for i in range(3)]
    assert (await client.get(f"{N}/unread-count", headers=h)).json() == {"count": 3}
    lst = (await client.get(N, headers=h)).json()
    assert [x["title"] for x in lst] == ["T2", "T1", "T0"] and all(x["read_at"] is None for x in lst)
    r = await client.post(f"{N}/{ids[0]}/read", headers=h)
    assert r.status_code == 200 and r.json()["read_at"] is not None
    assert (await client.get(f"{N}/unread-count", headers=h)).json() == {"count": 2}
    assert len((await client.get(f"{N}?unread=true", headers=h)).json()) == 2
    assert len((await client.get(f"{N}?unread=false", headers=h)).json()) == 1
    assert (await client.post(f"{N}/read-all", headers=h)).json() == {"count": 0}
    assert (await client.get(f"{N}/unread-count", headers=h)).json() == {"count": 0}
    assert (await client.delete(f"{N}/{ids[1]}", headers=h)).status_code == 204
    assert len((await client.get(N, headers=h)).json()) == 2
    assert (await client.delete(f"{N}/{uuid.uuid4()}", headers=h)).status_code == 404
    assert (await client.get(N)).status_code == 401


async def test_tenant_isolation(client):
    a, ha = await user_headers(client, "a@example.com")
    b, hb = await user_headers(client, "b@example.com")
    n = await add(a.id, "trend")
    assert (await client.get(N, headers=hb)).json() == []
    assert (await client.get(f"{N}/unread-count", headers=hb)).json() == {"count": 0}
    assert (await client.post(f"{N}/{n.id}/read", headers=hb)).status_code == 404
    assert (await client.delete(f"{N}/{n.id}", headers=hb)).status_code == 404
    await client.post(f"{N}/read-all", headers=hb)  # fremde Meldungen bleiben ungelesen
    assert (await client.get(f"{N}/unread-count", headers=ha)).json() == {"count": 1}
    async with session_maker()() as db:
        assert await db.get(Notification, n.id) is not None


async def test_admin_message_to_all_and_single(client):
    admin, hadm = await user_headers(client, "admin@example.com", role="admin")
    a, ha = await user_headers(client, "a@example.com")
    b, hb = await user_headers(client, "b@example.com")
    await client.put(f"{N}/settings", headers=hb, json={"kinds": [{"kind": "admin_message", "enabled": False, "push": False}]})
    assert (await client.post("/api/v1/admin/notifications", headers=ha, json={"title": "x", "body": "y"})).status_code == 403
    r = await client.post("/api/v1/admin/notifications", headers=hadm, json={"title": "Wartung", "body": "Morgen kurze Wartung."})
    assert r.status_code == 201 and r.json() == {"sent": 2, "skipped": 1}  # admin selbst + a; b hat die Art abgeschaltet
    got = (await client.get(N, headers=ha)).json()
    assert got[0]["kind"] == "admin_message" and got[0]["title"] == "Wartung" and got[0]["body"] == "Morgen kurze Wartung."
    assert (await client.get(N, headers=hb)).json() == []
    r = await client.post("/api/v1/admin/notifications", headers=hadm, json={"title": "Nur a", "body": "Hallo", "user_ids": [str(a.id)]})
    assert r.json() == {"sent": 1, "skipped": 0}
    assert len((await client.get(N, headers=ha)).json()) == 2
    assert len((await client.get(N, headers=hadm)).json()) == 1  # Admin sieht nur eigene Meldungen
    assert (await client.post("/api/v1/admin/notifications", headers=hadm, json={"title": "", "body": "y"})).status_code == 422
    async with session_maker()() as db:
        ev = (await db.scalars(select(AuditEvent).where(AuditEvent.action == "admin.notification_sent"))).all()
        assert len(ev) == 2 and "Wartung" not in str([e.details for e in ev])  # Audit ohne Inhalt


async def test_admin_cannot_read_health_data_of_others(client):
    from datetime import date
    from .helpers_reports import STEPS, seed_daily
    a, ha = await user_headers(client, "a@example.com")
    _, hadm = await user_headers(client, "admin@example.com", role="admin")
    await seed_daily(a.id, STEPS, {date(2026, 10, 1): 9999})
    assert (await client.get("/api/v1/data/series?type=HKQuantityTypeIdentifierStepCount", headers=hadm)).json()["points"] == []
    assert (await client.get("/api/v1/data/types", headers=hadm)).json() == []
