"""Hilfen für die KI-Tests: Fake-Anbieter über httpx.MockTransport (keine echten Netzwerkaufrufe) und synthetische Daten."""
import json
import uuid
from collections.abc import Callable
from datetime import UTC, datetime, timedelta

import httpx

from health_api.ai import gateway

from .helpers import bearer, login, make_user

DEV = {"name": "iPhone", "platform": "ios"}
STEPS = "HKQuantityTypeIdentifierStepCount"
WEIGHT = "HKQuantityTypeIdentifierBodyMass"
HRV = "HKQuantityTypeIdentifierHeartRateVariabilitySDNN"
MENSTRUAL = "HKCategoryTypeIdentifierMenstrualFlow"
KEY = "sk-test-SECRETKEY-1234"


class FakeAi:
    """Skriptierter Anbieter. `replies`: Liste von Antworten (httpx.Response oder Callable(request) -> Response)."""

    def __init__(self) -> None:
        self.replies: list = []
        self.requests: list[httpx.Request] = []
        self.default: Callable | None = None

    def push(self, *replies) -> "FakeAi":
        self.replies.extend(replies)
        return self

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if self.replies:
            r = self.replies.pop(0)
        elif self.default:
            r = self.default
        else:
            return httpx.Response(500, json={"error": "unscripted"})
        return r(request) if callable(r) else r

    def body(self, i: int = -1) -> dict:
        return json.loads(self.requests[i].content or b"{}")

    def install(self, monkeypatch) -> "FakeAi":
        monkeypatch.setattr(gateway, "make_http_client",
                            lambda timeout=None: httpx.AsyncClient(transport=httpx.MockTransport(self)))
        return self


def openai_reply(text: str | None = "Antwort", tools: list[tuple[str, dict]] | None = None, usage=(100, 20)) -> httpx.Response:
    msg: dict = {"role": "assistant", "content": text}
    if tools:
        msg["tool_calls"] = [{"id": f"call_{i}", "type": "function", "function": {"name": n, "arguments": json.dumps(a)}}
                             for i, (n, a) in enumerate(tools)]
    return httpx.Response(200, json={"choices": [{"message": msg}], "usage": {"prompt_tokens": usage[0], "completion_tokens": usage[1]}})


def anthropic_reply(text: str | None = "Antwort", tools: list[tuple[str, dict]] | None = None, usage=(100, 20)) -> httpx.Response:
    content: list = [{"type": "text", "text": text}] if text else []
    content += [{"type": "tool_use", "id": f"toolu_{i}", "name": n, "input": a} for i, (n, a) in enumerate(tools or [])]
    return httpx.Response(200, json={"content": content, "usage": {"input_tokens": usage[0], "output_tokens": usage[1]}})


def ollama_reply(text: str = "Antwort", tools: list[tuple[str, dict]] | None = None, usage=(100, 20)) -> httpx.Response:
    msg: dict = {"role": "assistant", "content": text}
    if tools:
        msg["tool_calls"] = [{"function": {"name": n, "arguments": a}} for n, a in tools]
    return httpx.Response(200, json={"message": msg, "prompt_eval_count": usage[0], "eval_count": usage[1]})


REPLY = {"openai": openai_reply, "anthropic": anthropic_reply, "ollama": ollama_reply}


async def user_client(client, email="a@example.com", role="member") -> dict:
    await make_user(email, role=role)
    t = (await login(client, email, device=DEV)).json()
    return {"h": bearer(t), "dev": t["device_id"]}


async def upload(client, who: dict, type_: str, rows: list[tuple[datetime, float | None, int | None]]) -> None:
    samples = [{"hk_uuid": str(uuid.uuid4()), "start": s.isoformat(), "end": (s + timedelta(minutes=5)).isoformat(), "value": v,
                "category_value": c, "unit": "count", "source_name": "Watch"} for s, v, c in rows]
    r = await client.post("/api/v1/sync/batches", headers=who["h"], json={
        "batch_id": str(uuid.uuid4()), "device_id": who["dev"], "data_type": type_, "samples": samples, "anchor": None,
        "history_complete": False})
    assert r.status_code == 200, r.text


def day(n: int, hour: int = 10) -> datetime:
    return datetime(2026, 3, 1, hour, 0, tzinfo=UTC) + timedelta(days=n)


async def configure(client, admin_h: dict, kind: str = "openai", *, key: str | None = KEY, prices=(3.0, 15.0), model="gpt-test",
                    base_url: str | None = None) -> dict:
    """Legt Anbieter + Modell an (über die Admin-API) und gibt die IDs zurück."""
    r = await client.post("/api/v1/admin/ai/providers", headers=admin_h, json={
        "kind": kind, "name": f"{kind}-prov", "api_key": key, "base_url": base_url})
    assert r.status_code == 201, r.text
    pid = r.json()["id"]
    r = await client.post("/api/v1/admin/ai/models", headers=admin_h, json={
        "provider_id": pid, "model_id": model, "display_name": "Test-Modell", "price_input_per_mtok": prices[0],
        "price_output_per_mtok": prices[1]})
    assert r.status_code == 201, r.text
    return {"provider_id": pid, "model_id": r.json()["id"]}


async def consent(client, h: dict, sensitive: bool = False) -> None:
    r = await client.post("/api/v1/ai/consent", headers=h, json={"general": True, "sensitive": sensitive})
    assert r.status_code == 200, r.text
