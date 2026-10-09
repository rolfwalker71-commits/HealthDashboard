import httpx
import pytest

from health_api.ai import gateway
from health_api.ai.crypto import decrypt_secret, encrypt_secret
from health_api.ai.gateway import GatewayError, ProviderConfig, ToolCall

from .ai_helpers import KEY, FakeAi, anthropic_reply, ollama_reply, openai_reply

TOOLS = [{"name": "get_latest", "description": "d", "parameters": {"type": "object", "properties": {}}}]
HISTORY = [
    {"role": "user", "content": "Wie schwer bin ich?"},
    {"role": "assistant", "content": "", "tool_calls": [ToolCall("c1", "get_latest", {"types": ["BodyMass"]}),
                                                         ToolCall("c2", "get_latest", {"types": ["StepCount"]})]},
    {"role": "tool", "tool_call_id": "c1", "name": "get_latest", "content": '{"a":1}'},
    {"role": "tool", "tool_call_id": "c2", "name": "get_latest", "content": '{"b":2}'},
]


async def test_openai_request_and_response(monkeypatch):
    fake = FakeAi().push(openai_reply(None, [("get_latest", {"types": ["BodyMass"]})], usage=(11, 7))).install(monkeypatch)
    r = await gateway.chat(ProviderConfig("openai", None, KEY), "m1", "SYS", HISTORY[:1], TOOLS)
    req = fake.requests[0]
    assert str(req.url) == "https://api.openai.com/v1/chat/completions"
    assert req.headers["authorization"] == f"Bearer {KEY}"
    body = fake.body()
    assert body["model"] == "m1" and body["messages"][0] == {"role": "system", "content": "SYS"}
    assert body["tools"][0]["type"] == "function" and body["tools"][0]["function"]["name"] == "get_latest"
    assert r.tool_calls == [ToolCall("call_0", "get_latest", {"types": ["BodyMass"]})]
    assert (r.usage.input, r.usage.output) == (11, 7) and r.text == ""


async def test_openai_replays_tool_results(monkeypatch):
    fake = FakeAi().push(openai_reply("Fertig")).install(monkeypatch)
    await gateway.chat(ProviderConfig("openai", "http://localhost:8080/v1/", None), "m", "S", HISTORY, TOOLS)
    assert str(fake.requests[0].url) == "http://localhost:8080/v1/chat/completions"  # eigener Endpunkt, ohne Schlüssel
    assert "authorization" not in fake.requests[0].headers
    msgs = fake.body()["messages"]
    assert msgs[2]["tool_calls"][0]["function"]["arguments"] == '{"types": ["BodyMass"]}'
    assert [m["role"] for m in msgs] == ["system", "user", "assistant", "tool", "tool"]
    assert msgs[3]["tool_call_id"] == "c1"


async def test_anthropic_request_and_tool_results_merged(monkeypatch):
    fake = FakeAi().push(anthropic_reply("Hallo", [("get_latest", {"types": ["x"]})], usage=(5, 9)), anthropic_reply("ok")).install(monkeypatch)
    cfg = ProviderConfig("anthropic", None, KEY)
    r = await gateway.chat(cfg, "claude-x", "SYS", HISTORY[:1], TOOLS)
    req = fake.requests[0]
    assert str(req.url) == "https://api.anthropic.com/v1/messages"
    assert req.headers["x-api-key"] == KEY and req.headers["anthropic-version"] == "2023-06-01"
    assert fake.body()["system"] == "SYS" and fake.body()["tools"][0]["input_schema"]["type"] == "object"
    assert r.text == "Hallo" and r.tool_calls[0].id == "toolu_0" and (r.usage.input, r.usage.output) == (5, 9)
    await gateway.chat(cfg, "claude-x", "SYS", HISTORY, TOOLS)
    msgs = fake.body()["messages"]
    assert [m["role"] for m in msgs] == ["user", "assistant", "user"]  # beide Werkzeugergebnisse in EINER Benutzernachricht
    assert [b["type"] for b in msgs[2]["content"]] == ["tool_result", "tool_result"]
    assert msgs[1]["content"][0] == {"type": "tool_use", "id": "c1", "name": "get_latest", "input": {"types": ["BodyMass"]}}


async def test_ollama_request_and_response(monkeypatch):
    fake = FakeAi().push(ollama_reply("", [("get_latest", {"types": ["a"]})], usage=(8, 3)), ollama_reply("fertig")).install(monkeypatch)
    cfg = ProviderConfig("ollama", "http://ollama.local:11434", None)
    r = await gateway.chat(cfg, "llama3", "SYS", HISTORY[:1], TOOLS)
    assert str(fake.requests[0].url) == "http://ollama.local:11434/api/chat"
    assert fake.body()["stream"] is False and "authorization" not in fake.requests[0].headers
    assert r.tool_calls[0].arguments == {"types": ["a"]} and (r.usage.input, r.usage.output) == (8, 3)
    await gateway.chat(cfg, "llama3", "SYS", HISTORY, TOOLS)
    msgs = fake.body()["messages"]
    assert msgs[2]["tool_calls"][0]["function"]["arguments"] == {"types": ["BodyMass"]}
    assert msgs[3] == {"role": "tool", "tool_name": "get_latest", "content": '{"a":1}'}


@pytest.mark.parametrize("status,kind", [(401, "unauthorized"), (403, "unauthorized"), (429, "rate_limit"), (404, "not_found"),
                                         (400, "bad_request"), (503, "server")])
async def test_http_errors_are_mapped_without_secrets(monkeypatch, status, kind):
    FakeAi().push(httpx.Response(status, json={"error": {"message": f"bad key {KEY} secret prompt"}})).install(monkeypatch)
    with pytest.raises(GatewayError) as e:
        await gateway.chat(ProviderConfig("openai", None, KEY), "m", "S", HISTORY[:1], [])
    assert e.value.kind == kind and e.value.status == status
    for lang in ("de", "en"):
        assert KEY not in gateway.error_message(e.value.kind, lang) and "secret prompt" not in gateway.error_message(kind, lang)


async def test_network_errors(monkeypatch):
    def boom(exc):
        def h(request):
            raise exc
        return h
    for exc, kind in ((httpx.ConnectError("no route"), "unreachable"), (httpx.ReadTimeout("slow"), "timeout")):
        FakeAi().push(boom(exc)).install(monkeypatch)
        with pytest.raises(GatewayError) as e:
            await gateway.chat(ProviderConfig("ollama", None, None), "m", "S", HISTORY[:1], [])
        assert e.value.kind == kind


async def test_invalid_response_and_missing_key(monkeypatch):
    FakeAi().push(httpx.Response(200, content=b"<html>")).push(httpx.Response(200, json={"unexpected": 1})).install(monkeypatch)
    for _ in range(2):
        with pytest.raises(GatewayError) as e:
            await gateway.chat(ProviderConfig("openai", None, KEY), "m", "S", HISTORY[:1], [])
        assert e.value.kind == "invalid_response"
    with pytest.raises(GatewayError) as e:
        await gateway.chat(ProviderConfig("anthropic", None, None), "m", "S", HISTORY[:1], [])
    assert e.value.kind == "no_key"


async def test_list_models_for_all_providers(monkeypatch):
    fake = FakeAi().push(
        httpx.Response(200, json={"data": [{"id": "gpt-a"}, {"id": "gpt-b"}]}),
        httpx.Response(200, json={"data": [{"id": "claude-a", "display_name": "Claude A"}]}),
        httpx.Response(200, json={"models": [{"name": "llama3:8b"}]}),
    ).install(monkeypatch)
    assert [m["model_id"] for m in await gateway.list_models(ProviderConfig("openai", None, KEY))] == ["gpt-a", "gpt-b"]
    a = await gateway.list_models(ProviderConfig("anthropic", None, KEY))
    assert a == [{"model_id": "claude-a", "display_name": "Claude A"}]
    assert await gateway.list_models(ProviderConfig("ollama", None, None)) == [{"model_id": "llama3:8b", "display_name": "llama3:8b"}]
    assert [str(r.url) for r in fake.requests] == ["https://api.openai.com/v1/models", "https://api.anthropic.com/v1/models?limit=100",
                                                   "http://localhost:11434/api/tags"]
    assert all(r.method == "GET" for r in fake.requests)


def test_crypto_roundtrip_and_unreadable_ciphertext(monkeypatch):
    token = encrypt_secret(KEY)
    assert KEY not in token and decrypt_secret(token) == KEY
    assert decrypt_secret("kaputt") is None and decrypt_secret(None) is None
    from health_api.ai import crypto
    from health_api.config import get_settings
    monkeypatch.setattr(crypto, "get_settings", lambda: get_settings().model_copy(update={"secret_key": "x" * 40}))
    assert decrypt_secret(token) is None  # anderer Hauptschlüssel -> nicht lesbar
