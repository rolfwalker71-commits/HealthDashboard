"""Benutzer-Endpunkte der optionalen KI (/api/v1/ai). Ohne konfigurierten Anbieter meldet /ai/status enabled=false."""
import logging
import uuid
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..ai import agent, explain, gateway, service, voice
from ..ai.tools import ToolError, period
from ..ai.tools import ToolContext as _Ctx
from ..db import get_session
from ..deps import audit, client_ip, current_user, get_limiter
from ..models import User, utcnow
from ..models_ai import AiConsent, AiConversation, AiMessage
from ..ratelimit import RateLimiter
from ..schemas_ai import (
    ConsentIn, ConversationDetail, ConversationIn, ConversationOut, ExplainIn, MessageIn, MessageOut, SpeechIn, VoiceIn,
)

log = logging.getLogger("health_api.ai")
router = APIRouter(prefix="/ai", tags=["ai"])


def _t(user: User, de: str, en: str, lang: str | None = None) -> str:
    return de if service.lang_of(user, lang) == "de" else en


def _consent_out(c: service.ConsentState) -> dict:
    return dict(general=c.general, sensitive=c.sensitive, version=c.version, text_version=c.text_version, cloud_voice=c.cloud_voice)


@router.get("/status")
async def ai_status(user: User = Depends(current_user), db: AsyncSession = Depends(get_session)):
    models = await service.active_models(db)
    default = await service.pick_model(db) if models else None
    vc = await voice.get_config(db)
    return dict(
        enabled=bool(models), consent=_consent_out(await service.get_consent(db, user)),
        voice=dict(cloud_available=vc.enabled, limit_reached=vc.limit_reached),
        models=[dict(id=str(m.id), name=m.display_name, provider_kind=p.kind) for m, p in models],
        default_model_id=str(default[0].id) if default else None,
    )


@router.post("/consent")
async def grant_consent(body: ConsentIn, request: Request, user: User = Depends(current_user), db: AsyncSession = Depends(get_session)):
    if not body.general:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT,
                            _t(user, "Die allgemeine Zustimmung ist Voraussetzung. Zum Widerrufen DELETE /ai/consent verwenden.",
                               "General consent is required. Use DELETE /ai/consent to revoke."))
    now, tv = utcnow(), await service.text_version(db)
    row = await db.get(AiConsent, user.id)
    if row is None:
        row = AiConsent(user_id=user.id, version=tv)
        db.add(row)
    row.general_at, row.revoked_at, row.version = now, None, tv
    row.sensitive_at = now if body.sensitive else None
    await audit(db, "ai.consent_granted", user_id=user.id, ip=client_ip(request), sensitive=body.sensitive)
    await db.commit()
    return _consent_out(await service.get_consent(db, user))


@router.delete("/consent")
async def revoke_consent(request: Request, user: User = Depends(current_user), db: AsyncSession = Depends(get_session)):
    row = await db.get(AiConsent, user.id)
    if row is not None and row.revoked_at is None:
        row.revoked_at, row.sensitive_at, row.cloud_voice_at = utcnow(), None, None
        await audit(db, "ai.consent_revoked", user_id=user.id, ip=client_ip(request))
        await db.commit()
    return _consent_out(await service.get_consent(db, user))


@router.put("/voice")
async def set_cloud_voice(body: VoiceIn, request: Request, user: User = Depends(current_user), db: AsyncSession = Depends(get_session)):
    """Cloud-Stimme für die eigene Person ein- oder ausschalten (Zustimmung: Coach-Texte gehen an Google)."""
    if not (await service.get_consent(db, user)).general:
        raise HTTPException(status.HTTP_403_FORBIDDEN, _t(user, "Für die KI fehlt deine Zustimmung.", "Your consent for the AI is missing."))
    row = await db.get(AiConsent, user.id)
    row.cloud_voice_at = utcnow() if body.cloud else None
    await audit(db, "ai.cloud_voice_on" if body.cloud else "ai.cloud_voice_off", user_id=user.id, ip=client_ip(request))
    await db.commit()
    return _consent_out(await service.get_consent(db, user))


@router.post("/speech")
async def speech(body: SpeechIn, user: User = Depends(current_user), db: AsyncSession = Depends(get_session),
                 limiter: RateLimiter = Depends(get_limiter)):
    """Spricht einen Text mit der Cloud-Stimme (MP3). Der Browser fällt bei jedem Fehler auf die Browser-Stimme zurück."""
    lang = service.lang_of(user, body.lang)
    consent = await service.get_consent(db, user)
    if not consent.general or not consent.cloud_voice:
        raise HTTPException(status.HTTP_403_FORBIDDEN, _t(user, "Die Cloud-Stimme ist für dich nicht eingeschaltet.",
                                                           "The cloud voice is not switched on for you.", lang))
    if not await limiter.hit(f"speech:{user.id}", 90, 60):
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, _t(user, "Zu viele Anfragen. Bitte kurz warten.", "Too many requests. Please wait.", lang))
    try:
        audio = await voice.synthesize(db, body.text, lang, body.rate)
    except voice.VoiceError as e:
        code = {"not_configured": status.HTTP_409_CONFLICT, "limit_reached": status.HTTP_429_TOO_MANY_REQUESTS,
                "bad_request": status.HTTP_422_UNPROCESSABLE_CONTENT}.get(e.kind, status.HTTP_502_BAD_GATEWAY)
        raise HTTPException(code, e.message(lang)) from e
    return Response(content=audio, media_type="audio/mpeg", headers={"Cache-Control": "no-store"})


async def _require_ready(db: AsyncSession, user: User, model_id: uuid.UUID | None, lang: str | None = None):
    """Aktiv + Zustimmung + Modell. Reihenfolge: 409 (aus), 403 (keine Zustimmung), 422 (Modell)."""
    if not await service.active_models(db):
        raise HTTPException(status.HTTP_409_CONFLICT, _t(user, "Die KI ist nicht aktiviert.", "AI is not enabled.", lang))
    consent = await service.get_consent(db, user)
    if not consent.general:
        raise HTTPException(status.HTTP_403_FORBIDDEN, _t(
            user, "Für den KI-Assistenten fehlt deine Zustimmung.", "Your consent for the AI assistant is missing.", lang))
    picked = await service.pick_model(db, model_id)
    if picked is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, _t(user, "Dieses Modell ist nicht verfügbar.", "This model is not available.", lang))
    return consent, picked


async def _own(db: AsyncSession, user: User, cid: uuid.UUID) -> AiConversation:
    c = await db.get(AiConversation, cid)
    if c is None or c.user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, _t(user, "Konversation nicht gefunden.", "Conversation not found."))
    return c


@router.get("/conversations", response_model=list[ConversationOut])
async def list_conversations(user: User = Depends(current_user), db: AsyncSession = Depends(get_session)):
    return list(await db.scalars(select(AiConversation).where(AiConversation.user_id == user.id)
                                 .order_by(AiConversation.updated_at.desc()).limit(200)))


@router.post("/conversations", response_model=ConversationOut, status_code=status.HTTP_201_CREATED)
async def create_conversation(body: ConversationIn, user: User = Depends(current_user), db: AsyncSession = Depends(get_session)):
    _, (model, _p) = await _require_ready(db, user, body.model_id)
    c = AiConversation(user_id=user.id, title=(body.title or "").strip()[:200], model_id=model.id)
    db.add(c)
    await db.commit()
    return c


@router.get("/conversations/{cid}", response_model=ConversationDetail)
async def get_conversation(cid: uuid.UUID, user: User = Depends(current_user), db: AsyncSession = Depends(get_session)):
    c = await _own(db, user, cid)
    msgs = list(await db.scalars(select(AiMessage).where(AiMessage.conversation_id == c.id).order_by(AiMessage.created_at)))
    return ConversationDetail(**ConversationOut.model_validate(c).model_dump(), messages=[MessageOut.model_validate(m) for m in msgs])


@router.delete("/conversations/{cid}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_conversation(cid: uuid.UUID, user: User = Depends(current_user), db: AsyncSession = Depends(get_session)):
    c = await _own(db, user, cid)
    await db.delete(c)
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/conversations/{cid}/messages")
async def send_message(cid: uuid.UUID, body: MessageIn, user: User = Depends(current_user), db: AsyncSession = Depends(get_session)):
    c = await _own(db, user, cid)
    lang = service.lang_of(user, body.lang)
    consent, (model, provider) = await _require_ready(db, user, body.model_id, body.lang)
    if body.model_id is None and c.model_id and (pm := await service.pick_model(db, c.model_id)):
        model, provider = pm
    user_msg = AiMessage(conversation_id=c.id, role="user", content=body.content.strip(), created_at=utcnow())
    db.add(user_msg)
    if not c.title:
        c.title = " ".join(body.content.split())[:60]
    await db.commit()
    rows = (await db.execute(select(AiMessage.role, AiMessage.content).where(AiMessage.conversation_id == c.id)
                             .order_by(AiMessage.created_at))).all()
    history = agent.build_history([(r, t) for r, t in rows])
    try:
        res = await agent.run_agent(db, user, model, provider, history, sensitive=consent.sensitive, lang=lang,
                                    persona=body.persona, context=body.context.model_dump() if body.context else None)
    except gateway.GatewayError as e:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, gateway.error_message(e.kind, lang)) from None
    except Exception as e:  # noqa: BLE001 - nie Details (Inhalte, Schlüssel) nach aussen
        log.warning("assistant failed error=%s", type(e).__name__)
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, gateway.error_message("server", lang)) from None
    reply = AiMessage(conversation_id=c.id, role="assistant", content=res.text, tool_calls=res.trace or None,
                      input_tokens=res.input_tokens, output_tokens=res.output_tokens,
                      created_at=max(utcnow(), user_msg.created_at + timedelta(microseconds=1)))
    db.add(reply)
    c.model_id = model.id
    c.updated_at = utcnow()
    await db.commit()
    return dict(user_message=MessageOut.model_validate(user_msg), assistant_message=MessageOut.model_validate(reply),
                conversation=ConversationOut.model_validate(c))


@router.post("/explain")
async def explain_metric(body: ExplainIn, user: User = Depends(current_user), db: AsyncSession = Depends(get_session)):
    """Kurze Erklärung der statistischen Entwicklung einer Kennzahl (nur aggregierte Werte gehen an den Anbieter)."""
    lang = service.lang_of(user, body.lang)
    consent, (model, provider) = await _require_ready(db, user, body.model_id, body.lang)
    try:
        start, end = period(_Ctx(db=db, user=user), {"from": body.start, "to": body.end})
        out = await explain.explain_trend(db, user, model, provider, metric=body.metric, start=start, end=end,
                                          interval=body.interval, sensitive=consent.sensitive, lang=lang)
    except ToolError as e:
        code = status.HTTP_403_FORBIDDEN if e.code == "not_released" else status.HTTP_422_UNPROCESSABLE_CONTENT
        text = _t(user, "Diese Daten sind für den Assistenten nicht freigegeben (sensible Daten).",
                  "This data is not released to the assistant (sensitive data).", body.lang) if e.code == "not_released" else e.message
        raise HTTPException(code, text) from None
    except gateway.GatewayError as e:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, gateway.error_message(e.kind, lang)) from None
    return dict(text=out["text"], model=model.display_name, disclaimer=_t(user, "Keine Diagnose.", "Not a diagnosis.", body.lang))
