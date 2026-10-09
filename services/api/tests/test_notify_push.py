import base64
import json

import pytest
from sqlalchemy import func, select

from health_api.db import session_maker
from health_api.models import SystemSetting
from health_api.models_notify import Notification, PushSubscription
from health_api.notify import push as pushmod
from health_api.notify.service import notify
from health_api.notify.vapid import get_vapid

from .helpers_reports import load_user, user_headers

P = "/api/v1/push"
SUB = {"endpoint": "https://push.example.test/send/abc123", "keys": {"p256dh": "BPkey", "auth": "authsecret"}, "user_agent": "TestBrowser"}


@pytest.fixture
def sent(monkeypatch):
    calls: list[dict] = []

    async def fake(subscription, payload, vapid_pem, subject):
        calls.append(dict(endpoint=subscription["endpoint"], payload=json.loads(payload), pem=vapid_pem, subject=subject))
    monkeypatch.setattr(pushmod, "sender", fake)
    return calls


async def sub_count(uid=None):
    async with session_maker()() as db:
        q = select(func.count()).select_from(PushSubscription)
        if uid:
            q = q.where(PushSubscription.user_id == uid)
        return await db.scalar(q)


async def test_vapid_key_created_once_and_private_key_encrypted(client):
    _, h = await user_headers(client)
    r = await client.get(f"{P}/vapid-public-key", headers=h)
    key = r.json()["public_key"]
    raw = base64.urlsafe_b64decode(key + "=" * (-len(key) % 4))
    assert len(raw) == 65 and raw[0] == 4  # unkomprimierter P-256-Punkt
    assert (await client.get(f"{P}/vapid-public-key", headers=h)).json()["public_key"] == key  # stabil
    async with session_maker()() as db:
        row = await db.get(SystemSetting, "vapid")
        assert "BEGIN" not in json.dumps(row.value) and row.value["private_enc"].startswith("gAAAA")  # Fernet-Token
        pub, pem = await get_vapid(db)
        assert pub == key and pem.startswith("-----BEGIN PRIVATE KEY-----")
    assert (await client.get(f"{P}/vapid-public-key")).status_code == 401


async def test_vapid_private_key_depends_on_secret_key(client, monkeypatch):
    _, h = await user_headers(client)
    await client.get(f"{P}/vapid-public-key", headers=h)
    from health_api import config
    monkeypatch.setenv("HEALTH_SECRET_KEY", "another-secret-key-another-secret-key-99")
    config.get_settings.cache_clear()
    try:
        async with session_maker()() as db:
            with pytest.raises(Exception):  # noqa: B017 - InvalidToken
                await get_vapid(db)
    finally:
        monkeypatch.undo()
        config.get_settings.cache_clear()


async def test_subscribe_update_unsubscribe(client):
    u, h = await user_headers(client)
    assert (await client.post(f"{P}/subscribe", headers=h, json=SUB)).status_code == 204
    assert (await client.post(f"{P}/subscribe", headers=h, json={**SUB, "keys": {"p256dh": "neu", "auth": "neu2"}})).status_code == 204
    assert await sub_count(u.id) == 1
    async with session_maker()() as db:
        s = (await db.scalars(select(PushSubscription))).one()
        assert (s.p256dh, s.auth, s.user_agent) == ("neu", "neu2", "TestBrowser")
    st = (await client.get("/api/v1/notifications/settings", headers=h)).json()
    assert st["subscriptions"] == 1
    assert (await client.request("DELETE", f"{P}/subscribe", headers=h, json={"endpoint": SUB["endpoint"]})).status_code == 204
    assert await sub_count(u.id) == 0
    for bad in ({**SUB, "endpoint": "http://insecure.example/x"}, {**SUB, "keys": {"p256dh": ""}}, {"endpoint": "https://x.example/abc"}):
        assert (await client.post(f"{P}/subscribe", headers=h, json=bad)).status_code == 422


async def test_unsubscribe_only_affects_own_subscription(client):
    a, ha = await user_headers(client, "a@example.com")
    b, hb = await user_headers(client, "b@example.com")
    await client.post(f"{P}/subscribe", headers=ha, json=SUB)
    await client.request("DELETE", f"{P}/subscribe", headers=hb, json={"endpoint": SUB["endpoint"]})
    assert await sub_count(a.id) == 1


async def test_push_test_uses_mock_sender(client, sent):
    u, h = await user_headers(client)
    assert (await client.post(f"{P}/test", headers=h)).json() == {"subscriptions": 0, "delivered": 0}
    await client.post(f"{P}/subscribe", headers=h, json=SUB)
    r = (await client.post(f"{P}/test", headers=h)).json()
    assert r == {"subscriptions": 1, "delivered": 1}
    assert len(sent) == 1 and sent[0]["endpoint"] == SUB["endpoint"] and sent[0]["pem"].startswith("-----BEGIN PRIVATE KEY")
    assert sent[0]["payload"]["title"] == "Testbenachrichtigung" and sent[0]["subject"].startswith("mailto:")


async def test_dead_subscriptions_are_removed(client, monkeypatch):
    u, h = await user_headers(client)
    await client.post(f"{P}/subscribe", headers=h, json=SUB)
    await client.post(f"{P}/subscribe", headers=h, json={**SUB, "endpoint": "https://push.example.test/send/alive"})

    async def fake(subscription, payload, pem, subject):
        if subscription["endpoint"].endswith("abc123"):
            raise pushmod.PushGone
    monkeypatch.setattr(pushmod, "sender", fake)
    assert (await client.post(f"{P}/test", headers=h)).json() == {"subscriptions": 2, "delivered": 1}
    async with session_maker()() as db:
        eps = [s.endpoint for s in await db.scalars(select(PushSubscription))]
    assert eps == ["https://push.example.test/send/alive"]


async def test_transient_error_keeps_subscription(client, monkeypatch):
    u, h = await user_headers(client)
    await client.post(f"{P}/subscribe", headers=h, json=SUB)

    async def fake(*a):
        raise pushmod.PushFailed("HTTP 500")
    monkeypatch.setattr(pushmod, "sender", fake)
    assert (await client.post(f"{P}/test", headers=h)).json() == {"subscriptions": 1, "delivered": 0}
    assert await sub_count(u.id) == 1


async def test_notification_triggers_neutral_push(client, sent):
    u, h = await user_headers(client)
    await client.post(f"{P}/subscribe", headers=h, json=SUB)
    async with session_maker()() as db:
        user = await load_user(u.id)
        await notify(db, user, "trend", "Auffällige Entwicklung", "Dein 7-Tage-Mittel ... hoch. Wert 68 bpm", data=dict(metric="resting_hr"))
        await notify(db, user, "report_ready", "Bericht fertig", "...", push_text="Dein Wochenbericht ist fertig.")
        await db.commit()
    assert [c["payload"]["tag"] for c in sent] == ["trend", "report_ready"]
    assert sent[0]["payload"]["body"] == "Es gibt eine neue Auswertung zu deinen Daten."
    assert sent[1]["payload"]["body"] == "Dein Wochenbericht ist fertig." and sent[1]["payload"]["url"] == "/berichte"
    for c in sent:  # keine Gesundheitswerte im Push
        assert "68" not in json.dumps(c["payload"]) and "bpm" not in json.dumps(c["payload"])


async def test_push_off_per_kind_or_kind_disabled_or_no_subscription(client, sent):
    u, h = await user_headers(client)
    async with session_maker()() as db:
        await notify(db, await load_user(u.id), "trend", "t", "b")
        await db.commit()
    assert sent == []  # ohne Anmeldung kein Push, die Meldung entsteht trotzdem
    await client.post(f"{P}/subscribe", headers=h, json=SUB)
    await client.put("/api/v1/notifications/settings", headers=h, json={"kinds": [
        {"kind": "trend", "enabled": True, "push": False}, {"kind": "goal_achieved", "enabled": False, "push": True}]})
    async with session_maker()() as db:
        user = await load_user(u.id)
        assert await notify(db, user, "trend", "t", "b") is not None
        assert await notify(db, user, "goal_achieved", "t", "b") is None
        await db.commit()
    assert sent == []
    async with session_maker()() as db:
        assert await db.scalar(select(func.count()).select_from(Notification)) == 2


async def test_push_failure_never_blocks_notification(client, monkeypatch):
    u, h = await user_headers(client)
    await client.post(f"{P}/subscribe", headers=h, json=SUB)

    async def boom(*a):
        raise RuntimeError("Netzwerk")
    monkeypatch.setattr(pushmod, "sender", boom)
    async with session_maker()() as db:
        n = await notify(db, await load_user(u.id), "trend", "t", "b")
        await db.commit()
    assert n is not None
    assert len((await client.get("/api/v1/notifications", headers=h)).json()) == 1
