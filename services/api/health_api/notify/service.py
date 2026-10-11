"""Erzeugen von Benachrichtigungen unter Beachtung der Benutzereinstellungen; optional mit Web-Push."""
import logging
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from ..models import User
from ..models_notify import Notification, NotificationEvent, NotificationSetting, PushSubscription
from ..reporting.fmt import lang_of
from . import push as pushmod
from .texts import nt

log = logging.getLogger("health_api.notify")

KINDS = ("sync_problem", "import_error", "report_ready", "goal_progress", "goal_achieved", "trend", "admin_message", "weekly_summary",
         "checkup", "checkup_report")
OPT_IN = {"checkup_report"}  # ohne ausdrückliche Wahl aus (kostet KI-Aufrufe und sendet Auszüge an den Anbieter)
PUSH_URL = {"weekly_summary": "/", "checkup": "/", "checkup_report": "/", "report_ready": "/berichte", "goal_progress": "/ziele", "goal_achieved": "/ziele"}


async def load_settings(db: AsyncSession, user_id) -> dict[str, dict[str, bool]]:
    out = {k: dict(enabled=k not in OPT_IN, push=True) for k in KINDS}
    for r in await db.scalars(select(NotificationSetting).where(NotificationSetting.user_id == user_id)):
        if r.kind in out:
            out[r.kind] = dict(enabled=r.enabled, push=r.push)
    return out


async def claim(db: AsyncSession, user_id, key: str) -> bool:
    """Merkt sich einen Anlass (z. B. «Ziel X, Woche Y, erreicht»). False, wenn er schon vorkam."""
    try:
        async with db.begin_nested():
            db.add(NotificationEvent(user_id=user_id, key=key))
        return True
    except IntegrityError:
        return False


async def recent_event(db: AsyncSession, user_id, prefix: str, days: int) -> bool:
    since = datetime.now(UTC) - timedelta(days=days)
    n = await db.scalar(select(func.count()).select_from(NotificationEvent).where(
        NotificationEvent.user_id == user_id, NotificationEvent.key.like(prefix + "%"), NotificationEvent.created_at >= since))
    return bool(n)


async def notify(db: AsyncSession, user: User, kind: str, title: str, body: str, *, data: dict[str, Any] | None = None,
                 push_text: str | None = None, dedupe_key: str | None = None) -> Notification | None:
    """Legt eine Benachrichtigung an (sofern die Art aktiviert ist) und versendet optional Web-Push.
    Mit `dedupe_key` entsteht je Anlass höchstens eine Meldung. Der Aufrufer committet."""
    if kind not in KINDS:
        raise ValueError(kind)
    if dedupe_key and not await claim(db, user.id, dedupe_key):
        return None
    settings = (await load_settings(db, user.id))[kind]
    if not settings["enabled"]:
        return None
    n = Notification(user_id=user.id, kind=kind, title=title[:200], body=body, data=data or {})
    db.add(n)
    await db.flush()
    if settings["push"]:
        lang = lang_of(user)
        try:
            if await db.scalar(select(func.count()).select_from(PushSubscription).where(PushSubscription.user_id == user.id)):
                await pushmod.send_to_user(db, user.id, dict(
                    title=nt(lang, "app"), body=push_text or nt(lang, f"push.{kind}"), tag=kind,
                    url=PUSH_URL.get(kind, "/benachrichtigungen")))
        except Exception as e:  # Versandfehler dürfen die Benachrichtigung nie verhindern
            log.warning("Push fehlgeschlagen (%s)", type(e).__name__)
    return n
