"""Cloud-Stimme (Google Cloud Text-to-Speech): Opt-in je Person, ein Schlüssel für die Installation, Monatslimit, Rückfall."""
import base64
import json

import httpx
from sqlalchemy import select

from health_api.ai import voice
from health_api.db import session_maker
from health_api.models_ai import AiSetting

from .ai_helpers import FakeAi, consent, user_client

AI, ADM = "/api/v1/ai", "/api/v1/admin/ai"
KEY = "AIza-test-SECRET-key-9876"
MP3 = b"ID3\x04fake-mp3-bytes"


def google_ok(audio: bytes = MP3) -> httpx.Response:
    return httpx.Response(200, json={"audioContent": base64.b64encode(audio).decode()})


async def setup(client):
    admin = await user_client(client, "admin@example.com", "admin")
    a = await user_client(client, "a@example.com")
    return admin, a


async def configure_voice(client, admin, **extra):
    r = await client.put(f"{ADM}/voice", headers=admin["h"], json={"enabled": True, "api_key": KEY, **extra})
    assert r.status_code == 200, r.text
    return r.json()


async def opt_in(client, who):
    await consent(client, who["h"])
    r = await client.put(f"{AI}/voice", headers=who["h"], json={"cloud": True})
    assert r.status_code == 200, r.text
    assert r.json()["cloud_voice"] is True


async def test_off_by_default_and_requires_consent_and_opt_in(client):
    admin, a = await setup(client)
    st = (await client.get(f"{AI}/status", headers=a["h"])).json()
    assert st["voice"] == {"cloud_available": False, "limit_reached": False} and st["consent"]["cloud_voice"] is False
    assert (await client.post(f"{AI}/speech", headers=a["h"], json={"text": "Hallo"})).status_code == 403  # nicht eingeschaltet
    assert (await client.put(f"{AI}/voice", headers=a["h"], json={"cloud": True})).status_code == 403  # ohne KI-Zustimmung
    await configure_voice(client, admin)
    await consent(client, a["h"])
    assert (await client.post(f"{AI}/speech", headers=a["h"], json={"text": "Hallo"})).status_code == 403  # Zustimmung allein genügt nicht
    assert (await client.get(f"{AI}/status", headers=a["h"])).json()["voice"]["cloud_available"] is True


async def test_admin_key_is_encrypted_and_never_returned_and_admin_only(client):
    admin, a = await setup(client)
    out = await configure_voice(client, admin, monthly_limit=500, voice_de="de-DE-Chirp3-HD-Charon")
    assert KEY not in json.dumps(out) and out["api_key_set"] is True and out["api_key_last4"] == "9876"
    assert out["monthly_limit"] == 500 and out["voice_de"] == "de-DE-Chirp3-HD-Charon" and out["voice_en"] == voice.DEFAULT_VOICES["en"]
    async with session_maker()() as db:
        stored = json.dumps({r.key: r.value for r in (await db.scalars(select(AiSetting))).all()})
    assert KEY not in stored and "tts_api_key" in stored  # nur verschlüsselt gespeichert
    assert (await client.get(f"{ADM}/voice", headers=a["h"])).status_code == 403
    assert (await client.put(f"{ADM}/voice", headers=a["h"], json={"enabled": False})).status_code == 403
    bad = await client.put(f"{ADM}/voice", headers=admin["h"], json={"voice_de": "ungültig; DROP"})
    assert bad.status_code == 422
    cleared = (await client.put(f"{ADM}/voice", headers=admin["h"], json={"clear_api_key": True})).json()
    assert cleared["api_key_set"] is False and cleared["available"] is False


async def test_speech_returns_audio_sends_key_in_header_and_counts_characters(client, monkeypatch):
    admin, a = await setup(client)
    await configure_voice(client, admin)
    await opt_in(client, a)
    fake = FakeAi().push(google_ok()).install(monkeypatch)
    r = await client.post(f"{AI}/speech", headers=a["h"], json={"text": "Dein  Ruhepuls\nist gut.", "lang": "de", "rate": 1.15})
    assert r.status_code == 200 and r.content == MP3 and r.headers["content-type"] == "audio/mpeg"
    assert r.headers["cache-control"] == "no-store"
    req = fake.requests[0]
    assert str(req.url) == voice.GOOGLE_URL and "key=" not in str(req.url)  # Schlüssel nie in der Adresse
    assert req.headers["x-goog-api-key"] == KEY
    body = json.loads(req.content)
    assert body["input"]["text"] == "Dein Ruhepuls ist gut."
    assert body["voice"] == {"languageCode": "de-DE", "name": "de-DE-Chirp3-HD-Aoede"} and body["audioConfig"]["speakingRate"] == 1.15
    out = (await client.get(f"{ADM}/voice", headers=admin["h"])).json()
    assert out["used_chars"] == len("Dein Ruhepuls ist gut.") and out["used_calls"] == 1
    fake = FakeAi().push(google_ok()).install(monkeypatch)
    await client.post(f"{AI}/speech", headers=a["h"], json={"text": "Hello", "lang": "en"})
    assert json.loads(fake.requests[0].content)["voice"]["name"] == "en-GB-Chirp3-HD-Aoede"


async def test_monthly_limit_stops_the_cloud_voice(client, monkeypatch):
    admin, a = await setup(client)
    await configure_voice(client, admin, monthly_limit=25)
    await opt_in(client, a)
    fake = FakeAi().push(google_ok()).install(monkeypatch)
    assert (await client.post(f"{AI}/speech", headers=a["h"], json={"text": "Zwanzig Zeichen lang"})).status_code == 200
    r = await client.post(f"{AI}/speech", headers=a["h"], json={"text": "Das passt nicht mehr hinein"})
    assert r.status_code == 429 and "Browser-Stimme" in r.json()["detail"]
    assert len(fake.requests) == 1  # kein Aufruf bei Google über dem Limit
    st = (await client.get(f"{AI}/status", headers=a["h"])).json()["voice"]
    assert st["limit_reached"] is False  # 20 von 25 Zeichen
    await client.put(f"{ADM}/voice", headers=admin["h"], json={"monthly_limit": 20})
    assert (await client.get(f"{AI}/status", headers=a["h"])).json()["voice"]["limit_reached"] is True
    await client.put(f"{ADM}/voice", headers=admin["h"], json={"monthly_limit": 0})  # 0 = ohne Limit
    FakeAi().push(google_ok()).install(monkeypatch)
    assert (await client.post(f"{AI}/speech", headers=a["h"], json={"text": "Wieder möglich"})).status_code == 200


async def test_errors_are_mapped_and_never_leak_text_or_key(client, monkeypatch):
    admin, a = await setup(client)
    await configure_voice(client, admin)
    await opt_in(client, a)
    for status, expect in ((403, 502), (400, 422), (500, 502), (429, 502)):
        FakeAi().push(httpx.Response(status, json={"error": {"message": f"geheim {KEY} Dein Text"}})).install(monkeypatch)
        r = await client.post(f"{AI}/speech", headers=a["h"], json={"text": "Dein Text"})
        assert r.status_code == expect, status
        assert KEY not in r.text and "geheim" not in r.text
    FakeAi().push(httpx.Response(200, json={"audioContent": "!!kein base64!!"})).install(monkeypatch)
    assert (await client.post(f"{AI}/speech", headers=a["h"], json={"text": "x"})).status_code == 502
    out = (await client.get(f"{ADM}/voice", headers=admin["h"])).json()
    assert out["used_chars"] == 0  # nur erfolgreiche Aufrufe zählen


async def test_validation_and_switching_off(client, monkeypatch):
    admin, a = await setup(client)
    await configure_voice(client, admin)
    await opt_in(client, a)
    h = a["h"]
    assert (await client.post(f"{AI}/speech", headers=h, json={"text": ""})).status_code == 422
    assert (await client.post(f"{AI}/speech", headers=h, json={"text": "x" * 4501})).status_code == 422
    assert (await client.post(f"{AI}/speech", headers=h, json={"text": "ä" * 2500})).status_code == 422  # mehr als 4500 Bytes
    assert (await client.post(f"{AI}/speech", headers=h, json={"text": "ok", "rate": 3})).status_code == 422
    assert (await client.post(f"{AI}/speech", headers=h, json={"text": "ok", "lang": "fr"})).status_code == 422
    # ausschalten durch die Person
    await client.put(f"{AI}/voice", headers=h, json={"cloud": False})
    assert (await client.post(f"{AI}/speech", headers=h, json={"text": "ok"})).status_code == 403
    # Widerruf der KI-Zustimmung schaltet die Cloud-Stimme mit aus
    await client.put(f"{AI}/voice", headers=h, json={"cloud": True})
    assert (await client.get(f"{AI}/status", headers=h)).json()["consent"]["cloud_voice"] is True
    await client.delete(f"{AI}/consent", headers=h)
    assert (await client.get(f"{AI}/status", headers=h)).json()["consent"]["cloud_voice"] is False
    await consent(client, h)
    assert (await client.get(f"{AI}/status", headers=h)).json()["consent"]["cloud_voice"] is False  # nicht stillschweigend wieder an
    # Administration schaltet ab
    await client.put(f"{AI}/voice", headers=h, json={"cloud": True})
    await client.put(f"{ADM}/voice", headers=admin["h"], json={"enabled": False})
    assert (await client.post(f"{AI}/speech", headers=h, json={"text": "ok"})).status_code == 409


async def test_admin_test_endpoint(client, monkeypatch):
    admin, _ = await setup(client)
    r = (await client.post(f"{ADM}/voice/test", headers=admin["h"])).json()
    assert r["ok"] is False and r["error"] == "not_configured"
    await configure_voice(client, admin)
    FakeAi().push(httpx.Response(403, json={})).install(monkeypatch)
    r = (await client.post(f"{ADM}/voice/test", headers=admin["h"])).json()
    assert r["ok"] is False and r["error"] == "unauthorized" and "401/403" in r["message"]
    FakeAi().push(google_ok()).install(monkeypatch)
    assert (await client.post(f"{ADM}/voice/test", headers=admin["h"])).json() == {"ok": True}
