"""Web-Push-Versand. Der eigentliche Versand steckt hinter der austauschbaren Funktion `sender` (Tests ersetzen sie).
Push-Texte enthalten nie Gesundheitswerte; tote Abos (HTTP 404/410) werden entfernt."""
import asyncio
import json
import logging
import os
from collections.abc import Awaitable, Callable

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..models_notify import PushSubscription
from .vapid import get_vapid

log = logging.getLogger("health_api.push")


class PushGone(Exception):
    """Das Abo existiert beim Push-Dienst nicht mehr (404/410)."""


class PushFailed(Exception):
    pass


def vapid_subject() -> str:
    return os.environ.get("HEALTH_VAPID_SUBJECT", "mailto:admin@example.com")


async def _webpush(subscription: dict, payload: str, vapid_private_pem: str, subject: str) -> None:
    from py_vapid import Vapid01
    from pywebpush import WebPushException, webpush

    def send() -> None:
        try:
            webpush(subscription_info=subscription, data=payload, vapid_private_key=Vapid01.from_pem(vapid_private_pem.encode()),
                    vapid_claims={"sub": subject}, ttl=86400, timeout=10)
        except WebPushException as e:
            status = getattr(getattr(e, "response", None), "status_code", None)
            if status in (404, 410):
                raise PushGone from e
            raise PushFailed(f"HTTP {status}" if status else "Versand fehlgeschlagen") from None

    await asyncio.to_thread(send)


Sender = Callable[[dict, str, str, str], Awaitable[None]]
sender: Sender = _webpush


def set_sender(fn: Sender) -> None:
    global sender
    sender = fn


def subscription_info(s: PushSubscription) -> dict:
    return {"endpoint": s.endpoint, "keys": {"p256dh": s.p256dh, "auth": s.auth}}


async def send_to_user(db: AsyncSession, user_id, payload: dict) -> int:
    """Sendet an alle Abos des Benutzers. Gibt die Zahl erfolgreicher Zustellungen zurück."""
    subs = list(await db.scalars(select(PushSubscription).where(PushSubscription.user_id == user_id)))
    if not subs:
        return 0
    _, pem = await get_vapid(db)
    text = json.dumps(payload, ensure_ascii=False)
    ok, dead = 0, []
    for s in subs:
        try:
            await sender(subscription_info(s), text, pem, vapid_subject())
            ok += 1
        except PushGone:
            dead.append(s.id)
        except Exception as e:  # keine Inhalte loggen
            log.warning("Push-Versand fehlgeschlagen (%s)", type(e).__name__)
    if dead:
        await db.execute(delete(PushSubscription).where(PushSubscription.id.in_(dead)))
        await db.commit()
    return ok
