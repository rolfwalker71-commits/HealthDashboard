"""Cloud-Stimme (Google Cloud Text-to-Speech) als Opt-in: Sprachausgabe der Coach-Antworten mit einer natürlicheren Stimme.

- Ein Schlüssel für die Installation (Administration, verschlüsselt wie die KI-Schlüssel); jede Person schaltet die Stimme einzeln
  und mit eigener Zustimmung ein (`ai_consents.cloud_voice_at`).
- Der Text geht vom Browser über diesen Server an Google; der Schlüssel liegt nie im Browser. Es wird nichts gespeichert,
  nur ein Zähler der Zeichen je Monat (Kostenbremse). Fehler und Limit führen im Browser zur Browser-Stimme.
- Logs enthalten weder Texte noch Schlüssel."""
import base64
import logging
import re
from dataclasses import dataclass
from datetime import UTC, datetime

import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from . import gateway, service
from .crypto import decrypt_secret, encrypt_secret, last4

log = logging.getLogger("health_api.ai")

GOOGLE_URL = "https://texttospeech.googleapis.com/v1/text:synthesize"
DEFAULT_LIMIT = 900_000  # Zeichen je Monat und Installation, unter dem Gratis-Kontingent von 1 Mio. bei Chirp 3 HD
MAX_TEXT_BYTES = 4_500  # Google erlaubt höchstens 5000 Bytes je Anfrage
DEFAULT_VOICES = {"de": "de-DE-Chirp3-HD-Aoede", "en": "en-GB-Chirp3-HD-Aoede"}
VOICE_PATTERN = r"^[a-z]{2,3}-[A-Z]{2}-[A-Za-z0-9-]{1,60}$"
_VOICE_RE = re.compile(VOICE_PATTERN)

K_ENABLED, K_KEY, K_LIMIT, K_VOICE, K_USAGE = "tts_enabled", "tts_api_key", "tts_monthly_limit", "tts_voice_", "tts_usage"

_MESSAGES = {
    "not_configured": ("Die Cloud-Stimme ist nicht eingerichtet.", "The cloud voice is not set up."),
    "limit_reached": ("Das Monatslimit der Cloud-Stimme ist erreicht. Es gilt wieder die Browser-Stimme.",
                      "The monthly limit of the cloud voice is reached. The browser voice is used again."),
    "unauthorized": ("Google hat den Schlüssel abgelehnt (401/403). Ist die Text-to-Speech-API aktiviert?",
                     "Google rejected the key (401/403). Is the Text-to-Speech API enabled?"),
    "bad_request": ("Google hat die Anfrage abgelehnt (400/404). Stimmenname prüfen.", "Google rejected the request (400/404). Check the voice name."),
    "upstream": ("Die Cloud-Stimme ist gerade nicht erreichbar.", "The cloud voice is not reachable right now."),
}


class VoiceError(Exception):
    """kind: not_configured | limit_reached | unauthorized | bad_request | upstream"""

    def __init__(self, kind: str):
        super().__init__(kind)
        self.kind = kind

    def message(self, lang: str) -> str:
        de, en = _MESSAGES.get(self.kind, _MESSAGES["upstream"])
        return de if lang == "de" else en


@dataclass
class VoiceConfig:
    enabled: bool  # eingeschaltet und Schlüssel vorhanden
    switched_on: bool
    key_set: bool
    key_last4: str | None
    limit: int  # 0 = ohne Limit
    voices: dict[str, str]
    month: str
    used_chars: int
    used_calls: int

    @property
    def limit_reached(self) -> bool:
        return self.limit > 0 and self.used_chars >= self.limit


def month_key(now: datetime | None = None) -> str:
    return (now or datetime.now(UTC)).strftime("%Y-%m")


async def get_config(db: AsyncSession, now: datetime | None = None) -> VoiceConfig:
    token = await service.get_setting(db, K_KEY)
    key = decrypt_secret(token)
    switched = bool(await service.get_setting(db, K_ENABLED, False))
    usage = await service.get_setting(db, K_USAGE, {}) or {}
    month = month_key(now)
    cur = usage if usage.get("month") == month else {}
    voices = {}
    for lang, default in DEFAULT_VOICES.items():
        v = await service.get_setting(db, K_VOICE + lang)
        voices[lang] = v if isinstance(v, str) and _VOICE_RE.match(v) else default
    limit = await service.get_setting(db, K_LIMIT, DEFAULT_LIMIT)
    return VoiceConfig(
        enabled=switched and key is not None, switched_on=switched, key_set=key is not None, key_last4=last4(key) if key else None,
        limit=int(limit) if isinstance(limit, int) and limit >= 0 else DEFAULT_LIMIT, voices=voices, month=month,
        used_chars=int(cur.get("chars", 0)), used_calls=int(cur.get("calls", 0)))


async def save_settings(db: AsyncSession, *, enabled: bool | None = None, api_key: str | None = None, clear_api_key: bool = False,
                        monthly_limit: int | None = None, voices: dict[str, str] | None = None) -> None:
    if enabled is not None:
        await service.set_setting(db, K_ENABLED, enabled)
    if clear_api_key:
        await service.set_setting(db, K_KEY, None)
    elif api_key:
        await service.set_setting(db, K_KEY, encrypt_secret(api_key.strip()))
    if monthly_limit is not None:
        await service.set_setting(db, K_LIMIT, monthly_limit)
    for lang, v in (voices or {}).items():
        if lang in DEFAULT_VOICES and _VOICE_RE.match(v):
            await service.set_setting(db, K_VOICE + lang, v)


async def _add_usage(db: AsyncSession, chars: int, now: datetime | None = None) -> None:
    month = month_key(now)
    cur = await service.get_setting(db, K_USAGE, {}) or {}
    if cur.get("month") != month:
        cur = {"month": month, "chars": 0, "calls": 0}
    await service.set_setting(db, K_USAGE, {"month": month, "chars": int(cur.get("chars", 0)) + chars, "calls": int(cur.get("calls", 0)) + 1})
    await db.commit()


def normalize(text: str) -> str:
    """Steuerzeichen raus, Leerraum glätten."""
    return re.sub(r"\s+", " ", re.sub(r"[\x00-\x08\x0b-\x1f\x7f]", " ", text)).strip()


async def synthesize(db: AsyncSession, text: str, lang: str, rate: float = 1.0) -> bytes:
    """MP3-Audio zum Text. Wirft VoiceError; Texte und Schlüssel erscheinen weder in Logs noch in Fehlern."""
    cfg = await get_config(db)
    if not cfg.enabled:
        raise VoiceError("not_configured")
    text = normalize(text)
    n = len(text)
    if n == 0 or len(text.encode("utf-8")) > MAX_TEXT_BYTES:
        raise VoiceError("bad_request")
    if cfg.limit > 0 and cfg.used_chars + n > cfg.limit:
        raise VoiceError("limit_reached")
    key = decrypt_secret(await service.get_setting(db, K_KEY))
    if key is None:
        raise VoiceError("not_configured")
    voice = cfg.voices.get(lang) or cfg.voices["de"]
    payload = {"input": {"text": text}, "voice": {"languageCode": "-".join(voice.split("-")[:2]), "name": voice},
               "audioConfig": {"audioEncoding": "MP3", "speakingRate": max(0.5, min(1.5, rate))}}
    try:
        async with gateway.make_http_client(httpx.Timeout(connect=10.0, read=30.0, write=10.0, pool=10.0)) as c:
            r = await c.post(GOOGLE_URL, json=payload, headers={"X-Goog-Api-Key": key})
    except httpx.HTTPError as e:
        log.warning("cloud voice failed error=%s", type(e).__name__)
        raise VoiceError("upstream") from e
    if r.status_code in (401, 403):
        raise VoiceError("unauthorized")
    if r.status_code in (400, 404):
        raise VoiceError("bad_request")
    if r.status_code != 200:
        log.warning("cloud voice failed status=%s", r.status_code)
        raise VoiceError("upstream")
    try:
        audio = base64.b64decode(r.json()["audioContent"], validate=True)
    except Exception as e:  # noqa: BLE001
        raise VoiceError("upstream") from e
    if not audio:
        raise VoiceError("upstream")
    await _add_usage(db, n)
    return audio
