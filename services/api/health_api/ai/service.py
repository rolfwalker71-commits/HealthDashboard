"""Gemeinsame Hilfen: Einstellungen, Zustimmung, Modellauswahl, Aufruf mit Nutzungserfassung."""
import logging
import uuid
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..models import User, utcnow
from ..models_ai import AiConsent, AiModel, AiProvider, AiSetting, AiUsage
from . import gateway
from .crypto import decrypt_secret

log = logging.getLogger("health_api.ai")
DEFAULT_TEXT_VERSION = "1"


def lang_of(user: User, override: str | None = None) -> str:
    if override in ("de", "en"):
        return override
    return "de" if (user.locale or "de").lower().startswith("de") else "en"


async def get_setting(db: AsyncSession, key: str, default=None):
    row = await db.get(AiSetting, key)
    return row.value.get("v", default) if row else default


async def set_setting(db: AsyncSession, key: str, value) -> None:
    row = await db.get(AiSetting, key)
    if row is None:
        db.add(AiSetting(key=key, value={"v": value}))
    else:
        row.value = {"v": value}


async def text_version(db: AsyncSession) -> str:
    return str(await get_setting(db, "consent_text_version", DEFAULT_TEXT_VERSION))


@dataclass
class ConsentState:
    general: bool
    sensitive: bool
    version: str | None
    text_version: str
    cloud_voice: bool = False


async def get_consent(db: AsyncSession, user: User) -> ConsentState:
    tv = await text_version(db)
    row = await db.get(AiConsent, user.id)
    if row is None or row.general_at is None or row.revoked_at is not None or row.version != tv:
        return ConsentState(False, False, row.version if row else None, tv)
    return ConsentState(True, row.sensitive_at is not None, row.version, tv, cloud_voice=row.cloud_voice_at is not None)


async def active_models(db: AsyncSession) -> list[tuple[AiModel, AiProvider]]:
    rows = await db.execute(
        select(AiModel, AiProvider).join(AiProvider, AiProvider.id == AiModel.provider_id)
        .where(AiModel.enabled.is_(True), AiProvider.enabled.is_(True)).order_by(AiProvider.name, AiModel.display_name))
    return [(m, p) for m, p in rows.all()]


async def pick_model(db: AsyncSession, model_id: uuid.UUID | None = None) -> tuple[AiModel, AiProvider] | None:
    """Gewünschtes Modell, sonst Standardmodell, sonst das erste aktive."""
    models = await active_models(db)
    if not models:
        return None
    if model_id is not None:
        return next(((m, p) for m, p in models if m.id == model_id), None)
    default = await get_setting(db, "default_model_id")
    return next(((m, p) for m, p in models if str(m.id) == default), models[0])


def provider_config(p: AiProvider) -> gateway.ProviderConfig:
    return gateway.ProviderConfig(kind=p.kind, base_url=p.base_url, api_key=decrypt_secret(p.api_key_encrypted))


def estimate_cost(m: AiModel | None, usage: gateway.Usage) -> float | None:
    if m is None or usage.input is None and usage.output is None:
        return None
    parts = []
    if m.price_input_per_mtok is not None:
        parts.append((usage.input or 0) * m.price_input_per_mtok / 1_000_000)
    if m.price_output_per_mtok is not None:
        parts.append((usage.output or 0) * m.price_output_per_mtok / 1_000_000)
    return sum(parts) if parts else None


async def call_model(db: AsyncSession, user: User, model: AiModel, provider: AiProvider, system: str, messages: list[dict],
                     tools: list[dict], purpose: str) -> gateway.ChatResult:
    """Ein Anbieteraufruf. Die Nutzung wird sofort festgehalten (nur Zähler, keine Inhalte)."""
    result = await gateway.chat(provider_config(provider), model.model_id, system, messages, tools)
    db.add(AiUsage(user_id=user.id, model_id=model.id, model_name=model.display_name or model.model_id, provider_kind=provider.kind,
                   purpose=purpose, input_tokens=result.usage.input, output_tokens=result.usage.output,
                   estimated_cost=estimate_cost(model, result.usage), created_at=utcnow()))
    await db.commit()
    return result
