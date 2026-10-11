"""Administration der KI (/api/v1/admin/ai): Anbieter, Modelle, Preise, Verbindungstest, Nutzung.
Administratoren sehen hier weder Gesundheitsdaten noch Konversationsinhalte, nur Zähler."""
import uuid
from collections import defaultdict
from datetime import UTC, date, datetime, time, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..ai import gateway, service, voice
from ..ai.crypto import encrypt_secret, last4
from ..db import get_session
from ..deps import audit, client_ip, require_admin
from ..models import User, as_utc
from ..models_ai import AiModel, AiProvider, AiUsage
from ..schemas_ai import (
    AiSettingsIn, ImportModelsIn, ModelIn, ModelUpdate, ProviderIn, ProviderUpdate, VoiceSettingsIn,
)

router = APIRouter(prefix="/admin/ai", tags=["admin-ai"], dependencies=[Depends(require_admin)])


def _provider_out(p: AiProvider, model_count: int = 0) -> dict:
    return dict(id=str(p.id), kind=p.kind, name=p.name, base_url=p.base_url, enabled=p.enabled, api_key_set=bool(p.api_key_encrypted),
                api_key_last4=p.api_key_last4 if p.api_key_encrypted else None, model_count=model_count, created_at=p.created_at)


def _model_out(m: AiModel, p: AiProvider) -> dict:
    return dict(id=str(m.id), provider_id=str(m.provider_id), provider_name=p.name, provider_kind=p.kind, model_id=m.model_id,
                display_name=m.display_name, enabled=m.enabled, price_input_per_mtok=m.price_input_per_mtok,
                price_output_per_mtok=m.price_output_per_mtok)


async def _provider(db: AsyncSession, pid: uuid.UUID) -> AiProvider:
    p = await db.get(AiProvider, pid)
    if p is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Anbieter nicht gefunden.")
    return p


async def _model(db: AsyncSession, mid: uuid.UUID) -> tuple[AiModel, AiProvider]:
    m = await db.get(AiModel, mid)
    if m is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Modell nicht gefunden.")
    return m, await _provider(db, m.provider_id)


# ---------- Anbieter ----------

@router.get("/providers")
async def list_providers(db: AsyncSession = Depends(get_session)):
    counts = dict((await db.execute(select(AiModel.provider_id, func.count()).group_by(AiModel.provider_id))).all())
    return [_provider_out(p, counts.get(p.id, 0)) for p in await db.scalars(select(AiProvider).order_by(AiProvider.name))]


@router.post("/providers", status_code=status.HTTP_201_CREATED)
async def create_provider(body: ProviderIn, request: Request, admin: User = Depends(require_admin), db: AsyncSession = Depends(get_session)):
    p = AiProvider(kind=body.kind, name=body.name.strip(), base_url=body.base_url, enabled=body.enabled)
    if body.api_key and body.api_key.strip():
        p.api_key_encrypted, p.api_key_last4 = encrypt_secret(body.api_key.strip()), last4(body.api_key.strip())
    db.add(p)
    await audit(db, "ai.provider_created", user_id=admin.id, target_type="ai_provider", target_id=str(p.id), ip=client_ip(request), kind=p.kind)
    await db.commit()
    return _provider_out(p)


@router.patch("/providers/{pid}")
async def update_provider(pid: uuid.UUID, body: ProviderUpdate, request: Request, admin: User = Depends(require_admin),
                          db: AsyncSession = Depends(get_session)):
    p = await _provider(db, pid)
    sent = body.model_fields_set
    if body.name is not None:
        p.name = body.name.strip()
    if "base_url" in sent:
        p.base_url = body.base_url
    if body.enabled is not None:
        p.enabled = body.enabled
    if "api_key" in sent:
        key = (body.api_key or "").strip()
        p.api_key_encrypted, p.api_key_last4 = (encrypt_secret(key), last4(key)) if key else (None, None)
    await audit(db, "ai.provider_updated", user_id=admin.id, target_type="ai_provider", target_id=str(p.id), ip=client_ip(request),
                fields=sorted(sent))
    await db.commit()
    return _provider_out(p, await db.scalar(select(func.count()).select_from(AiModel).where(AiModel.provider_id == p.id)) or 0)


@router.delete("/providers/{pid}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_provider(pid: uuid.UUID, request: Request, admin: User = Depends(require_admin), db: AsyncSession = Depends(get_session)):
    p = await _provider(db, pid)
    await audit(db, "ai.provider_deleted", user_id=admin.id, target_type="ai_provider", target_id=str(p.id), ip=client_ip(request))
    await db.delete(p)
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/providers/{pid}/test")
async def test_provider(pid: uuid.UUID, db: AsyncSession = Depends(get_session)):
    """Verbindung testen; liefert immer 200 mit ok=true/false und einer verständlichen Meldung (ohne Geheimnisse)."""
    p = await _provider(db, pid)
    try:
        models = await gateway.list_models(service.provider_config(p))
    except gateway.GatewayError as e:
        return dict(ok=False, error=e.kind, status=e.status, message=gateway.error_message(e.kind, "de"),
                    message_en=gateway.error_message(e.kind, "en"))
    return dict(ok=True, model_count=len(models))


@router.get("/providers/{pid}/remote-models")
async def remote_models(pid: uuid.UUID, db: AsyncSession = Depends(get_session)):
    p = await _provider(db, pid)
    try:
        models = await gateway.list_models(service.provider_config(p))
    except gateway.GatewayError as e:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, gateway.error_message(e.kind, "de")) from None
    known = set(await db.scalars(select(AiModel.model_id).where(AiModel.provider_id == p.id)))
    return [dict(**m, added=m["model_id"] in known) for m in sorted(models, key=lambda m: m["model_id"])]


@router.post("/providers/{pid}/models/import", status_code=status.HTTP_201_CREATED)
async def import_models(pid: uuid.UUID, body: ImportModelsIn, request: Request, admin: User = Depends(require_admin),
                        db: AsyncSession = Depends(get_session)):
    p = await _provider(db, pid)
    known = set(await db.scalars(select(AiModel.model_id).where(AiModel.provider_id == p.id)))
    added = []
    for mid in dict.fromkeys(x.strip() for x in body.model_ids if x.strip()):
        if mid in known:
            continue
        m = AiModel(provider_id=p.id, model_id=mid[:200], display_name=mid[:200], enabled=True)
        db.add(m)
        added.append(m)
    await audit(db, "ai.models_imported", user_id=admin.id, target_type="ai_provider", target_id=str(p.id), ip=client_ip(request), count=len(added))
    await db.commit()
    return [_model_out(m, p) for m in added]


# ---------- Modelle ----------

@router.get("/models")
async def list_models(db: AsyncSession = Depends(get_session)):
    rows = await db.execute(select(AiModel, AiProvider).join(AiProvider, AiProvider.id == AiModel.provider_id)
                            .order_by(AiProvider.name, AiModel.display_name))
    return [_model_out(m, p) for m, p in rows.all()]


@router.post("/models", status_code=status.HTTP_201_CREATED)
async def create_model(body: ModelIn, request: Request, admin: User = Depends(require_admin), db: AsyncSession = Depends(get_session)):
    p = await _provider(db, body.provider_id)
    if await db.scalar(select(AiModel.id).where(AiModel.provider_id == p.id, AiModel.model_id == body.model_id)):
        raise HTTPException(status.HTTP_409_CONFLICT, "Dieses Modell ist bei diesem Anbieter bereits angelegt.")
    m = AiModel(provider_id=p.id, model_id=body.model_id.strip(), display_name=(body.display_name or body.model_id).strip(),
                enabled=body.enabled, price_input_per_mtok=body.price_input_per_mtok, price_output_per_mtok=body.price_output_per_mtok)
    db.add(m)
    await audit(db, "ai.model_created", user_id=admin.id, target_type="ai_model", target_id=str(m.id), ip=client_ip(request))
    await db.commit()
    return _model_out(m, p)


@router.patch("/models/{mid}")
async def update_model(mid: uuid.UUID, body: ModelUpdate, request: Request, admin: User = Depends(require_admin),
                       db: AsyncSession = Depends(get_session)):
    m, p = await _model(db, mid)
    sent = body.model_fields_set
    if body.display_name is not None:
        m.display_name = body.display_name.strip()
    if body.enabled is not None:
        m.enabled = body.enabled
    if "price_input_per_mtok" in sent:
        m.price_input_per_mtok = body.price_input_per_mtok
    if "price_output_per_mtok" in sent:
        m.price_output_per_mtok = body.price_output_per_mtok
    await audit(db, "ai.model_updated", user_id=admin.id, target_type="ai_model", target_id=str(m.id), ip=client_ip(request), fields=sorted(sent))
    await db.commit()
    return _model_out(m, p)


@router.delete("/models/{mid}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_model(mid: uuid.UUID, request: Request, admin: User = Depends(require_admin), db: AsyncSession = Depends(get_session)):
    m, _ = await _model(db, mid)
    await audit(db, "ai.model_deleted", user_id=admin.id, target_type="ai_model", target_id=str(m.id), ip=client_ip(request))
    await db.delete(m)
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ---------- Einstellungen ----------

async def _settings_out(db: AsyncSession) -> dict:
    return dict(default_model_id=await service.get_setting(db, "default_model_id"), consent_text_version=await service.text_version(db))


@router.get("/settings")
async def get_settings_(db: AsyncSession = Depends(get_session)):
    return await _settings_out(db)


@router.patch("/settings")
async def update_settings(body: AiSettingsIn, request: Request, admin: User = Depends(require_admin), db: AsyncSession = Depends(get_session)):
    sent = body.model_fields_set
    if "default_model_id" in sent:
        if body.default_model_id is not None:
            await _model(db, body.default_model_id)
        await service.set_setting(db, "default_model_id", str(body.default_model_id) if body.default_model_id else None)
    if body.consent_text_version:
        await service.set_setting(db, "consent_text_version", body.consent_text_version)
    await audit(db, "ai.settings_updated", user_id=admin.id, ip=client_ip(request), fields=sorted(sent))
    await db.commit()
    return await _settings_out(db)


# ---------- Cloud-Stimme ----------

async def _voice_out(db: AsyncSession) -> dict:
    c = await voice.get_config(db)
    return dict(enabled=c.switched_on, available=c.enabled, api_key_set=c.key_set, api_key_last4=c.key_last4, monthly_limit=c.limit,
                used_chars=c.used_chars, used_calls=c.used_calls, month=c.month, voice_de=c.voices["de"], voice_en=c.voices["en"],
                default_voice_de=voice.DEFAULT_VOICES["de"], default_voice_en=voice.DEFAULT_VOICES["en"], limit_reached=c.limit_reached)


@router.get("/voice")
async def get_voice(db: AsyncSession = Depends(get_session)):
    return await _voice_out(db)


@router.put("/voice")
async def update_voice(body: VoiceSettingsIn, request: Request, admin: User = Depends(require_admin), db: AsyncSession = Depends(get_session)):
    sent = body.model_fields_set
    await voice.save_settings(
        db, enabled=body.enabled, api_key=body.api_key, clear_api_key=body.clear_api_key, monthly_limit=body.monthly_limit,
        voices={k: v for k, v in (("de", body.voice_de), ("en", body.voice_en)) if v})
    await audit(db, "ai.voice_updated", user_id=admin.id, ip=client_ip(request), fields=sorted(sent - {"api_key"}),
                key_changed="api_key" in sent or body.clear_api_key)
    await db.commit()
    return await _voice_out(db)


@router.post("/voice/test")
async def test_voice(db: AsyncSession = Depends(get_session)):
    """Spricht einen kurzen Satz (zählt zur Monatsmenge) und meldet nur ok oder die Fehlerart."""
    try:
        await voice.synthesize(db, "Test", "de")
    except voice.VoiceError as e:
        return dict(ok=False, error=e.kind, message=e.message("de"), message_en=e.message("en"))
    return dict(ok=True)


# ---------- Nutzung ----------

@router.get("/usage")
async def usage(start: date | None = Query(default=None, alias="from"), end: date | None = Query(default=None, alias="to"),
                group: str = Query(default="day", pattern="^(user|model|day)$"), db: AsyncSession = Depends(get_session)):
    """Aufrufe, Tokens und geschätzte Kosten. Nur Zähler; keine Inhalte."""
    end = end or datetime.now(UTC).date()
    start = start or end - timedelta(days=29)
    if start > end or (end - start).days > 3660:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Ungültiger Zeitraum.")
    lo = datetime.combine(start, time.min, tzinfo=UTC)
    hi = datetime.combine(end + timedelta(days=1), time.min, tzinfo=UTC)
    rows = (await db.execute(
        select(AiUsage.user_id, AiUsage.model_name, AiUsage.provider_kind, AiUsage.input_tokens, AiUsage.output_tokens,
               AiUsage.estimated_cost, AiUsage.created_at).where(AiUsage.created_at >= lo, AiUsage.created_at < hi))).all()
    names = {}
    if group == "user":
        names = dict((await db.execute(select(User.id, User.display_name))).all())

    def blank():
        return dict(calls=0, input_tokens=0, output_tokens=0, cost=0.0, calls_without_tokens=0, calls_without_price=0)

    acc: dict[str, dict] = defaultdict(blank)
    labels: dict[str, str] = {}
    total = blank()
    for uid, model_name, kind, tin, tout, cost, at in rows:
        if group == "user":
            key, label = str(uid), names.get(uid, "?")
        elif group == "model":
            key = label = f"{model_name} ({kind})"
        else:
            key = label = as_utc(at).date().isoformat()
        labels[key] = label
        for a in (acc[key], total):
            a["calls"] += 1
            a["input_tokens"] += tin or 0
            a["output_tokens"] += tout or 0
            a["cost"] += cost or 0.0
            a["calls_without_tokens"] += 1 if tin is None and tout is None else 0
            a["calls_without_price"] += 1 if cost is None else 0
    out = [dict(key=k, label=labels[k], **{**v, "cost": round(v["cost"], 6)}) for k, v in acc.items()]
    out.sort(key=lambda r: r["key"] if group == "day" else -r["calls"])
    return dict(group=group, **{"from": start.isoformat(), "to": end.isoformat()}, rows=out, totals={**total, "cost": round(total["cost"], 6)},
                note="Geschätzte Kosten aus den vom Administrator gepflegten Preisen je 1 Mio. Tokens; ohne Preis oder Tokenangabe nicht berechenbar.")
