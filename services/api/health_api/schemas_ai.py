import uuid
from datetime import date, datetime
from typing import Literal
from urllib.parse import urlparse

from pydantic import BaseModel, ConfigDict, Field, field_validator

from .ai.voice import VOICE_PATTERN

PROVIDER_KIND = "^(openai|anthropic|ollama)$"


class ConsentIn(BaseModel):
    general: bool
    sensitive: bool = False


class ConversationIn(BaseModel):
    title: str | None = Field(default=None, max_length=200)
    model_id: uuid.UUID | None = None


class CoachContext(BaseModel):
    """Wo sich die Person gerade befindet: nur Kennungen, nie Werte. Der Server übernimmt nur bekannte Kennungen in den Prompt."""
    metric: str | None = Field(default=None, max_length=200, pattern=r"^[A-Za-z0-9_.:-]+$")  # HealthKit-/virtuelle Kennung
    group: str | None = Field(default=None, max_length=40, pattern=r"^[a-z][a-z0-9_]*$")  # Katalog-Gruppe
    screen: str | None = Field(default=None, max_length=40, pattern=r"^[A-Za-z0-9_./-]+$")  # Ansicht der Oberfläche


class MessageIn(BaseModel):
    content: str = Field(min_length=1, max_length=4000)
    model_id: uuid.UUID | None = None
    lang: str | None = Field(default=None, pattern="^(de|en)$")
    persona: str = Field(default="assistant", pattern="^(assistant|coach)$")
    context: CoachContext | None = None


class ExplainIn(BaseModel):
    model_config = ConfigDict(populate_by_name=True)
    metric: str = Field(min_length=1, max_length=200)
    start: date | None = Field(default=None, alias="from")
    end: date | None = Field(default=None, alias="to")
    interval: str | None = Field(default=None, pattern="^(day|week|month|year)$")
    model_id: uuid.UUID | None = None
    lang: str | None = Field(default=None, pattern="^(de|en)$")


def _url(v: str | None) -> str | None:
    if v is None or not v.strip():
        return None
    v = v.strip().rstrip("/")
    p = urlparse(v)
    if p.scheme not in ("http", "https") or not p.netloc or p.username or p.password:
        raise ValueError("Die Adresse muss mit http:// oder https:// beginnen (ohne Benutzername/Passwort).")
    return v


class ProviderIn(BaseModel):
    kind: str = Field(pattern=PROVIDER_KIND)
    name: str = Field(min_length=1, max_length=120)
    base_url: str | None = Field(default=None, max_length=500)
    api_key: str | None = Field(default=None, max_length=500)
    enabled: bool = True

    _check_url = field_validator("base_url")(_url)


class ProviderUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    base_url: str | None = Field(default=None, max_length=500)
    api_key: str | None = Field(default=None, max_length=500)  # "" oder null löscht den Schlüssel
    enabled: bool | None = None

    _check_url = field_validator("base_url")(_url)


class ModelIn(BaseModel):
    provider_id: uuid.UUID
    model_id: str = Field(min_length=1, max_length=200)
    display_name: str | None = Field(default=None, max_length=200)
    enabled: bool = True
    price_input_per_mtok: float | None = Field(default=None, ge=0, le=1_000_000)
    price_output_per_mtok: float | None = Field(default=None, ge=0, le=1_000_000)


class ModelUpdate(BaseModel):
    display_name: str | None = Field(default=None, min_length=1, max_length=200)
    enabled: bool | None = None
    price_input_per_mtok: float | None = Field(default=None, ge=0, le=1_000_000)
    price_output_per_mtok: float | None = Field(default=None, ge=0, le=1_000_000)


class ImportModelsIn(BaseModel):
    model_ids: list[str] = Field(min_length=1, max_length=200)


class VoiceIn(BaseModel):
    cloud: bool


class SpeechIn(BaseModel):
    text: str = Field(min_length=1, max_length=4500)
    lang: Literal["de", "en"] | None = None
    rate: float = Field(default=1.0, ge=0.5, le=1.5)


class VoiceSettingsIn(BaseModel):
    """Nur gesendete Felder werden geändert. `api_key` wird nie zurückgegeben."""
    enabled: bool | None = None
    api_key: str | None = Field(default=None, min_length=8, max_length=400)
    clear_api_key: bool = False
    monthly_limit: int | None = Field(default=None, ge=0, le=100_000_000)  # 0 = ohne Limit
    voice_de: str | None = Field(default=None, pattern=VOICE_PATTERN)
    voice_en: str | None = Field(default=None, pattern=VOICE_PATTERN)


class AiSettingsIn(BaseModel):
    default_model_id: uuid.UUID | None = None
    consent_text_version: str | None = Field(default=None, min_length=1, max_length=16)


class MessageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    role: str
    content: str
    tool_calls: list | None
    created_at: datetime


class ConversationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    title: str
    model_id: uuid.UUID | None
    created_at: datetime
    updated_at: datetime


class ConversationDetail(ConversationOut):
    messages: list[MessageOut]
