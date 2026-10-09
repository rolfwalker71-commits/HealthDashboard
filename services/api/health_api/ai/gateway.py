"""Einheitlicher Zugang zu OpenAI-, Anthropic- und Ollama-kompatiblen Anbietern (nicht streamend).

Interne Nachrichten (anbieterneutral):
  {"role": "user", "content": str}
  {"role": "assistant", "content": str, "tool_calls": [ToolCall, ...]}
  {"role": "tool", "tool_call_id": str, "name": str, "content": str}
Fehlermeldungen enthalten nie Schlüssel, Prompts oder Antworttexte des Anbieters.
"""
import json
import logging
from dataclasses import dataclass, field
from typing import Any

import httpx

log = logging.getLogger("health_api.ai")

KINDS = ("openai", "anthropic", "ollama")
DEFAULT_BASE = {"openai": "https://api.openai.com", "anthropic": "https://api.anthropic.com", "ollama": "http://localhost:11434"}
ANTHROPIC_VERSION = "2023-06-01"
MAX_OUTPUT_TOKENS = 2048


@dataclass
class ToolCall:
    id: str
    name: str
    arguments: dict[str, Any]


@dataclass
class Usage:
    input: int | None = None
    output: int | None = None


@dataclass
class ChatResult:
    text: str = ""
    tool_calls: list[ToolCall] = field(default_factory=list)
    usage: Usage = field(default_factory=Usage)


@dataclass
class ProviderConfig:
    kind: str
    base_url: str | None
    api_key: str | None


class GatewayError(Exception):
    """kind: unreachable | timeout | unauthorized | rate_limit | not_found | bad_request | server | invalid_response | no_key"""

    def __init__(self, kind: str, status: int | None = None):
        super().__init__(kind)
        self.kind = kind
        self.status = status


_MESSAGES = {
    "unreachable": ("Der KI-Anbieter ist nicht erreichbar. Bitte Adresse und Netzwerk prüfen.",
                    "The AI provider is not reachable. Please check the address and network."),
    "timeout": ("Der KI-Anbieter hat nicht rechtzeitig geantwortet.", "The AI provider did not respond in time."),
    "unauthorized": ("Der KI-Anbieter hat den API-Schlüssel abgelehnt (401/403).",
                     "The AI provider rejected the API key (401/403)."),
    "rate_limit": ("Der KI-Anbieter begrenzt die Anfragen oder das Kontingent ist erschöpft (429). Bitte später erneut versuchen.",
                   "The AI provider is rate limiting requests or the quota is used up (429). Please try again later."),
    "not_found": ("Modell oder Adresse beim KI-Anbieter nicht gefunden (404).",
                  "Model or address not found at the AI provider (404)."),
    "bad_request": ("Der KI-Anbieter hat die Anfrage abgelehnt (400). Das Modell unterstützt evtl. keine Werkzeuge.",
                    "The AI provider rejected the request (400). The model may not support tools."),
    "server": ("Der KI-Anbieter meldet einen Fehler. Bitte später erneut versuchen.",
               "The AI provider reported an error. Please try again later."),
    "invalid_response": ("Die Antwort des KI-Anbieters war unverständlich.", "The AI provider returned an unusable response."),
    "no_key": ("Für diesen Anbieter ist kein (gültiger) API-Schlüssel hinterlegt.",
               "No (valid) API key is stored for this provider."),
}


def error_message(kind: str, lang: str = "de") -> str:
    de, en = _MESSAGES.get(kind, _MESSAGES["server"])
    return de if lang == "de" else en


def make_http_client(timeout: httpx.Timeout | None = None) -> httpx.AsyncClient:
    """Fabrik für den HTTP-Client. Tests überschreiben diese Funktion (MockTransport)."""
    return httpx.AsyncClient(timeout=timeout or httpx.Timeout(connect=10.0, read=180.0, write=30.0, pool=10.0),
                             follow_redirects=False)


def _base(cfg: ProviderConfig) -> str:
    base = (cfg.base_url or DEFAULT_BASE[cfg.kind]).strip().rstrip("/")
    if cfg.kind in ("openai", "anthropic") and base.endswith("/v1"):
        base = base[:-3]
    return base


def _headers(cfg: ProviderConfig) -> dict[str, str]:
    h = {"Content-Type": "application/json"}
    if cfg.kind == "anthropic":
        h["x-api-key"] = cfg.api_key or ""
        h["anthropic-version"] = ANTHROPIC_VERSION
    elif cfg.api_key:
        h["Authorization"] = f"Bearer {cfg.api_key}"
    return h


def _check_key(cfg: ProviderConfig) -> None:
    if cfg.kind in ("openai", "anthropic") and not cfg.api_key and (cfg.base_url is None or cfg.kind == "anthropic"):
        raise GatewayError("no_key")


async def _request(method: str, url: str, cfg: ProviderConfig, payload: dict | None = None) -> dict:
    try:
        async with make_http_client() as client:
            r = await client.request(method, url, headers=_headers(cfg), json=payload)
    except httpx.TimeoutException:
        log.warning("ai provider timeout kind=%s", cfg.kind)
        raise GatewayError("timeout") from None
    except httpx.HTTPError:
        log.warning("ai provider unreachable kind=%s", cfg.kind)
        raise GatewayError("unreachable") from None
    if r.status_code >= 400:
        log.warning("ai provider error kind=%s status=%s", cfg.kind, r.status_code)
        s = r.status_code
        kind = ("unauthorized" if s in (401, 403) else "rate_limit" if s == 429 else "not_found" if s == 404
                else "bad_request" if s in (400, 422) else "server")
        raise GatewayError(kind, s)
    try:
        data = r.json()
    except ValueError:
        raise GatewayError("invalid_response", r.status_code) from None
    if not isinstance(data, dict):
        raise GatewayError("invalid_response", r.status_code)
    return data


def _int(v: Any) -> int | None:
    return v if isinstance(v, int) and not isinstance(v, bool) and v >= 0 else None


def _args(raw: Any) -> dict[str, Any]:
    if isinstance(raw, dict):
        return raw
    if isinstance(raw, str):
        try:
            v = json.loads(raw or "{}")
            return v if isinstance(v, dict) else {}
        except ValueError:
            return {"_invalid_json": True}
    return {}


# ---------- OpenAI ----------

def _openai_messages(system: str, messages: list[dict]) -> list[dict]:
    out: list[dict] = [{"role": "system", "content": system}]
    for m in messages:
        if m["role"] == "assistant" and m.get("tool_calls"):
            out.append({"role": "assistant", "content": m.get("content") or None, "tool_calls": [
                {"id": c.id, "type": "function", "function": {"name": c.name, "arguments": json.dumps(c.arguments)}}
                for c in m["tool_calls"]]})
        elif m["role"] == "tool":
            out.append({"role": "tool", "tool_call_id": m["tool_call_id"], "content": m["content"]})
        else:
            out.append({"role": m["role"], "content": m["content"]})
    return out


async def _openai_chat(cfg: ProviderConfig, model: str, system: str, messages: list[dict], tools: list[dict]) -> ChatResult:
    body: dict[str, Any] = {"model": model, "messages": _openai_messages(system, messages)}
    if tools:
        body["tools"] = [{"type": "function", "function": {"name": t["name"], "description": t["description"],
                                                            "parameters": t["parameters"]}} for t in tools]
    data = await _request("POST", f"{_base(cfg)}/v1/chat/completions", cfg, body)
    try:
        msg = data["choices"][0]["message"]
        calls = [ToolCall(id=str(c.get("id") or f"call_{i}"), name=c["function"]["name"], arguments=_args(c["function"].get("arguments")))
                 for i, c in enumerate(msg.get("tool_calls") or [])]
        u = data.get("usage") or {}
        return ChatResult(text=msg.get("content") or "", tool_calls=calls,
                          usage=Usage(_int(u.get("prompt_tokens")), _int(u.get("completion_tokens"))))
    except (KeyError, IndexError, TypeError, AttributeError):
        raise GatewayError("invalid_response") from None


# ---------- Anthropic ----------

def _anthropic_messages(messages: list[dict]) -> list[dict]:
    out: list[dict] = []

    def push(role: str, blocks: list[dict]) -> None:
        if out and out[-1]["role"] == role:
            out[-1]["content"].extend(blocks)
        else:
            out.append({"role": role, "content": blocks})

    for m in messages:
        if m["role"] == "assistant":
            blocks: list[dict] = [{"type": "text", "text": m["content"]}] if m.get("content") else []
            blocks += [{"type": "tool_use", "id": c.id, "name": c.name, "input": c.arguments} for c in m.get("tool_calls") or []]
            if blocks:
                push("assistant", blocks)
        elif m["role"] == "tool":
            push("user", [{"type": "tool_result", "tool_use_id": m["tool_call_id"], "content": m["content"]}])
        else:
            push("user", [{"type": "text", "text": m["content"]}])
    return out


async def _anthropic_chat(cfg: ProviderConfig, model: str, system: str, messages: list[dict], tools: list[dict]) -> ChatResult:
    body: dict[str, Any] = {"model": model, "max_tokens": MAX_OUTPUT_TOKENS, "system": system,
                            "messages": _anthropic_messages(messages)}
    if tools:
        body["tools"] = [{"name": t["name"], "description": t["description"], "input_schema": t["parameters"]} for t in tools]
    data = await _request("POST", f"{_base(cfg)}/v1/messages", cfg, body)
    try:
        text, calls = [], []
        for b in data["content"]:
            if b.get("type") == "text":
                text.append(b.get("text", ""))
            elif b.get("type") == "tool_use":
                calls.append(ToolCall(id=str(b["id"]), name=b["name"], arguments=_args(b.get("input"))))
        u = data.get("usage") or {}
        return ChatResult(text="".join(text), tool_calls=calls, usage=Usage(_int(u.get("input_tokens")), _int(u.get("output_tokens"))))
    except (KeyError, TypeError, AttributeError):
        raise GatewayError("invalid_response") from None


# ---------- Ollama ----------

def _ollama_messages(system: str, messages: list[dict]) -> list[dict]:
    out: list[dict] = [{"role": "system", "content": system}]
    for m in messages:
        if m["role"] == "assistant" and m.get("tool_calls"):
            out.append({"role": "assistant", "content": m.get("content") or "", "tool_calls": [
                {"function": {"name": c.name, "arguments": c.arguments}} for c in m["tool_calls"]]})
        elif m["role"] == "tool":
            out.append({"role": "tool", "tool_name": m["name"], "content": m["content"]})
        else:
            out.append({"role": m["role"], "content": m["content"]})
    return out


async def _ollama_chat(cfg: ProviderConfig, model: str, system: str, messages: list[dict], tools: list[dict]) -> ChatResult:
    body: dict[str, Any] = {"model": model, "messages": _ollama_messages(system, messages), "stream": False}
    if tools:
        body["tools"] = [{"type": "function", "function": {"name": t["name"], "description": t["description"],
                                                            "parameters": t["parameters"]}} for t in tools]
    data = await _request("POST", f"{_base(cfg)}/api/chat", cfg, body)
    try:
        msg = data["message"]
        calls = [ToolCall(id=f"call_{i}", name=c["function"]["name"], arguments=_args(c["function"].get("arguments")))
                 for i, c in enumerate(msg.get("tool_calls") or [])]
        return ChatResult(text=msg.get("content") or "", tool_calls=calls,
                          usage=Usage(_int(data.get("prompt_eval_count")), _int(data.get("eval_count"))))
    except (KeyError, TypeError, AttributeError):
        raise GatewayError("invalid_response") from None


_CHAT = {"openai": _openai_chat, "anthropic": _anthropic_chat, "ollama": _ollama_chat}


async def chat(cfg: ProviderConfig, model: str, system: str, messages: list[dict], tools: list[dict]) -> ChatResult:
    """Eine Anfrage an den Anbieter. `tools`: [{name, description, parameters(JSON-Schema)}]."""
    if cfg.kind not in _CHAT:
        raise GatewayError("bad_request")
    _check_key(cfg)
    return await _CHAT[cfg.kind](cfg, model, system, messages, tools)


async def list_models(cfg: ProviderConfig) -> list[dict[str, str]]:
    """Modelle des Anbieters: [{model_id, display_name}]. Dient auch als Verbindungstest."""
    if cfg.kind not in _CHAT:
        raise GatewayError("bad_request")
    _check_key(cfg)
    base = _base(cfg)
    try:
        if cfg.kind == "openai":
            data = await _request("GET", f"{base}/v1/models", cfg)
            return [{"model_id": str(m["id"]), "display_name": str(m["id"])} for m in data["data"] if "id" in m]
        if cfg.kind == "anthropic":
            data = await _request("GET", f"{base}/v1/models?limit=100", cfg)
            return [{"model_id": str(m["id"]), "display_name": str(m.get("display_name") or m["id"])} for m in data["data"] if "id" in m]
        data = await _request("GET", f"{base}/api/tags", cfg)
        return [{"model_id": str(m["name"]), "display_name": str(m["name"])} for m in data["models"] if "name" in m]
    except (KeyError, TypeError):
        raise GatewayError("invalid_response") from None
