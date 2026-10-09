import json

import httpx
from sqlalchemy import select, text

from health_api.ai.crypto import decrypt_secret
from health_api.db import session_maker
from health_api.models_ai import AiConversation, AiModel, AiProvider

from .ai_helpers import KEY, FakeAi, configure, consent, openai_reply, user_client

ADM = "/api/v1/admin/ai"


async def setup(client):
    admin = await user_client(client, "admin@example.com", "admin")
    a = await user_client(client, "a@example.com")
    return admin, a


async def test_only_admins_may_manage_ai(client):
    admin, a = await setup(client)
    ids = await configure(client, admin["h"])
    calls = [("get", "/providers", None), ("post", "/providers", {"kind": "ollama", "name": "x"}),
             ("patch", f"/providers/{ids['provider_id']}", {"name": "y"}), ("delete", f"/providers/{ids['provider_id']}", None),
             ("post", f"/providers/{ids['provider_id']}/test", None), ("get", f"/providers/{ids['provider_id']}/remote-models", None),
             ("get", "/models", None), ("post", "/models", {"provider_id": ids["provider_id"], "model_id": "x"}),
             ("patch", f"/models/{ids['model_id']}", {"enabled": False}), ("delete", f"/models/{ids['model_id']}", None),
             ("get", "/settings", None), ("patch", "/settings", {}), ("get", "/usage", None)]
    for method, path, body in calls:
        r = await client.request(method, ADM + path, headers=a["h"], json=body)
        assert r.status_code == 403, (method, path, r.status_code)
        r = await client.request(method, ADM + path, json=body)
        assert r.status_code == 401, (method, path)


async def test_api_key_is_encrypted_and_never_returned(client, caplog):
    admin, _ = await setup(client)
    r = await client.post(f"{ADM}/providers", headers=admin["h"], json={"kind": "openai", "name": "OpenAI", "api_key": KEY})
    assert r.status_code == 201
    body = r.json()
    assert body["api_key_set"] is True and body["api_key_last4"] == KEY[-4:] and KEY not in r.text
    for resp in (await client.get(f"{ADM}/providers", headers=admin["h"]),
                 await client.patch(f"{ADM}/providers/{body['id']}", headers=admin["h"], json={"name": "Neu"})):
        assert KEY not in resp.text and "api_key" in resp.text
        assert "api_key_encrypted" not in resp.text
    async with session_maker()() as db:
        p = await db.get(AiProvider, __import__("uuid").UUID(body["id"]))
        assert p.api_key_encrypted and KEY not in p.api_key_encrypted and decrypt_secret(p.api_key_encrypted) == KEY
        raw = (await db.execute(text("SELECT api_key_encrypted, api_key_last4 FROM ai_providers"))).one()
        assert KEY not in "".join(map(str, raw))  # auch roh in der DB kein Klartext
        audit_rows = (await db.execute(text("SELECT details FROM audit_events"))).all()
        assert KEY not in json.dumps([str(r) for r in audit_rows])
    # Schlüssel ersetzen / löschen / unverändert lassen
    r = await client.patch(f"{ADM}/providers/{body['id']}", headers=admin["h"], json={"api_key": "sk-new-ABCD9999"})
    assert r.json()["api_key_last4"] == "9999"
    r = await client.patch(f"{ADM}/providers/{body['id']}", headers=admin["h"], json={"enabled": False})
    assert r.json()["api_key_set"] is True and r.json()["enabled"] is False
    r = await client.patch(f"{ADM}/providers/{body['id']}", headers=admin["h"], json={"api_key": ""})
    assert r.json()["api_key_set"] is False and r.json()["api_key_last4"] is None
    assert KEY not in caplog.text


async def test_provider_validation(client):
    admin, _ = await setup(client)
    bad = [{"kind": "gemini", "name": "x"}, {"kind": "openai", "name": ""}, {"kind": "ollama", "name": "o", "base_url": "ftp://x"},
           {"kind": "ollama", "name": "o", "base_url": "http://user:pw@host"}, {"kind": "ollama", "name": "o", "base_url": "kein url"}]
    for body in bad:
        assert (await client.post(f"{ADM}/providers", headers=admin["h"], json=body)).status_code == 422, body
    r = await client.post(f"{ADM}/providers", headers=admin["h"], json={"kind": "ollama", "name": "Lokal", "base_url": "http://ollama:11434/"})
    assert r.status_code == 201 and r.json()["base_url"] == "http://ollama:11434" and r.json()["api_key_set"] is False


async def test_connection_test_and_model_loading(client, monkeypatch):
    admin, _ = await setup(client)
    ids = await configure(client, admin["h"], kind="ollama", key=None, model="llama3", base_url="http://ollama:11434")
    fake = FakeAi().push(httpx.Response(200, json={"models": [{"name": "llama3"}, {"name": "qwen3"}]}),
                         httpx.Response(200, json={"models": [{"name": "llama3"}, {"name": "qwen3"}]}),
                         httpx.Response(401, json={"error": "x"}),
                         lambda req: (_ for _ in ()).throw(httpx.ConnectError("down"))).install(monkeypatch)
    r = await client.post(f"{ADM}/providers/{ids['provider_id']}/test", headers=admin["h"])
    assert r.json() == {"ok": True, "model_count": 2} and str(fake.requests[0].url) == "http://ollama:11434/api/tags"
    r = await client.get(f"{ADM}/providers/{ids['provider_id']}/remote-models", headers=admin["h"])
    assert r.json() == [{"model_id": "llama3", "display_name": "llama3", "added": True},
                        {"model_id": "qwen3", "display_name": "qwen3", "added": False}]
    r = await client.post(f"{ADM}/providers/{ids['provider_id']}/test", headers=admin["h"])
    assert r.status_code == 200 and r.json()["ok"] is False and r.json()["error"] == "unauthorized" and "message_en" in r.json()
    r = await client.post(f"{ADM}/providers/{ids['provider_id']}/test", headers=admin["h"])
    assert r.json()["error"] == "unreachable"
    # Import vorhandener Modelle
    FakeAi().install(monkeypatch)
    r = await client.post(f"{ADM}/providers/{ids['provider_id']}/models/import", headers=admin["h"], json={"model_ids": ["llama3", "qwen3", "qwen3"]})
    assert r.status_code == 201 and [m["model_id"] for m in r.json()] == ["qwen3"]
    assert len((await client.get(f"{ADM}/models", headers=admin["h"])).json()) == 2


async def test_models_prices_and_default(client):
    admin, a = await setup(client)
    ids = await configure(client, admin["h"], prices=(1.0, 2.0))
    m = (await client.get(f"{ADM}/models", headers=admin["h"])).json()[0]
    assert m["price_input_per_mtok"] == 1.0 and m["provider_kind"] == "openai"
    r = await client.patch(f"{ADM}/models/{ids['model_id']}", headers=admin["h"], json={"price_input_per_mtok": 5.5, "price_output_per_mtok": None})
    assert r.json()["price_input_per_mtok"] == 5.5 and r.json()["price_output_per_mtok"] is None
    assert (await client.patch(f"{ADM}/models/{ids['model_id']}", headers=admin["h"], json={"price_input_per_mtok": -1})).status_code == 422
    dup = await client.post(f"{ADM}/models", headers=admin["h"], json={"provider_id": ids["provider_id"], "model_id": "gpt-test"})
    assert dup.status_code == 409
    m2 = (await client.post(f"{ADM}/models", headers=admin["h"], json={"provider_id": ids["provider_id"], "model_id": "gpt-2"})).json()
    r = await client.patch(f"{ADM}/settings", headers=admin["h"], json={"default_model_id": m2["id"]})
    assert r.json()["default_model_id"] == m2["id"]
    assert (await client.get("/api/v1/ai/status", headers=a["h"])).json()["default_model_id"] == m2["id"]
    assert (await client.patch(f"{ADM}/settings", headers=admin["h"], json={"default_model_id": "00000000-0000-0000-0000-000000000000"})).status_code == 404


async def test_usage_statistics_without_content(client, monkeypatch):
    admin, a = await setup(client)
    b = await user_client(client, "b@example.com")
    await configure(client, admin["h"], prices=(2.0, 10.0))
    for u in (a, b):
        await consent(client, u["h"])
    fake = FakeAi().install(monkeypatch)
    fake.default = openai_reply("Streng vertrauliche Antwort", usage=(1_000_000, 100_000))
    for who, n in ((a, 2), (b, 1)):
        cid = (await client.post("/api/v1/ai/conversations", headers=who["h"], json={})).json()["id"]
        for _ in range(n):
            r = await client.post(f"/api/v1/ai/conversations/{cid}/messages", headers=who["h"], json={"content": "Vertrauliche Frage"})
            assert r.status_code == 200
    by_user = (await client.get(f"{ADM}/usage?group=user", headers=admin["h"])).json()
    rows = {r["label"]: r for r in by_user["rows"]}
    assert rows["a"]["calls"] == 2 and rows["b"]["calls"] == 1
    assert rows["a"]["input_tokens"] == 2_000_000 and rows["a"]["output_tokens"] == 200_000 and rows["a"]["cost"] == 2 * (2.0 + 1.0)
    assert by_user["totals"]["calls"] == 3 and by_user["totals"]["cost"] == 9.0
    assert "vertraulich" not in json.dumps(by_user).lower() and "Frage" not in json.dumps(by_user)
    by_model = (await client.get(f"{ADM}/usage?group=model", headers=admin["h"])).json()
    assert by_model["rows"][0]["label"] == "Test-Modell (openai)" and by_model["rows"][0]["calls"] == 3
    by_day = (await client.get(f"{ADM}/usage?group=day", headers=admin["h"])).json()
    assert len(by_day["rows"]) == 1 and by_day["rows"][0]["calls"] == 3
    assert (await client.get(f"{ADM}/usage?group=day&from=2020-01-01&to=2020-01-31", headers=admin["h"])).json()["rows"] == []
    assert (await client.get(f"{ADM}/usage?group=zzz", headers=admin["h"])).status_code == 422
    # Admins haben keinen Zugriff auf Konversationen anderer
    for path in ("/conversations", "/messages"):
        assert (await client.get(f"{ADM}{path}", headers=admin["h"])).status_code == 404


async def test_usage_without_prices_or_tokens_is_flagged(client, monkeypatch):
    admin, a = await setup(client)
    await configure(client, admin["h"], prices=(None, None))
    await consent(client, a["h"])
    FakeAi().push(httpx.Response(200, json={"choices": [{"message": {"content": "ok"}}]})).install(monkeypatch)
    cid = (await client.post("/api/v1/ai/conversations", headers=a["h"], json={})).json()["id"]
    await client.post(f"/api/v1/ai/conversations/{cid}/messages", headers=a["h"], json={"content": "hi"})
    t = (await client.get(f"{ADM}/usage?group=model", headers=admin["h"])).json()["totals"]
    assert t["calls"] == 1 and t["calls_without_tokens"] == 1 and t["calls_without_price"] == 1 and t["cost"] == 0


async def test_deleting_provider_cascades_models_and_keeps_conversations(client, monkeypatch):
    admin, a = await setup(client)
    ids = await configure(client, admin["h"])
    await consent(client, a["h"])
    FakeAi().push(openai_reply("ok")).install(monkeypatch)
    cid = (await client.post("/api/v1/ai/conversations", headers=a["h"], json={})).json()["id"]
    await client.post(f"/api/v1/ai/conversations/{cid}/messages", headers=a["h"], json={"content": "hi"})
    assert (await client.delete(f"{ADM}/providers/{ids['provider_id']}", headers=admin["h"])).status_code == 204
    async with session_maker()() as db:
        assert (await db.scalars(select(AiModel))).first() is None
        conv = (await db.scalars(select(AiConversation))).one()
        assert conv.model_id is None
    st = (await client.get("/api/v1/ai/status", headers=a["h"])).json()
    assert st["enabled"] is False
