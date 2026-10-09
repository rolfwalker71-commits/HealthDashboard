"""Benachrichtigungszentrale, Einstellungen und Mitteilungen der Administration."""
import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from ..db import get_session
from ..deps import audit, client_ip, current_user, require_admin
from ..models import User
from ..models_notify import Notification, NotificationSetting, PushSubscription
from ..notify.service import KINDS, load_settings, notify
from ..notify.texts import nt
from ..schemas_notify import (
    AdminMessageIn, AdminMessageOut, NotificationOut, SettingsIn, SettingsOut, UnreadCount,
)

router = APIRouter(tags=["notifications"])


@router.get("/notifications", response_model=list[NotificationOut])
async def list_notifications(unread: bool | None = None, limit: int = 100, offset: int = 0,
                             user: User = Depends(current_user), db: AsyncSession = Depends(get_session)):
    q = select(Notification).where(Notification.user_id == user.id)
    if unread is True:
        q = q.where(Notification.read_at.is_(None))
    elif unread is False:
        q = q.where(Notification.read_at.is_not(None))
    q = q.order_by(Notification.created_at.desc()).limit(min(max(limit, 1), 500)).offset(max(offset, 0))
    return list(await db.scalars(q))


@router.get("/notifications/unread-count", response_model=UnreadCount)
async def unread_count(user: User = Depends(current_user), db: AsyncSession = Depends(get_session)):
    n = await db.scalar(select(func.count()).select_from(Notification).where(
        Notification.user_id == user.id, Notification.read_at.is_(None)))
    return UnreadCount(count=n or 0)


@router.post("/notifications/read-all", response_model=UnreadCount)
async def read_all(user: User = Depends(current_user), db: AsyncSession = Depends(get_session)):
    await db.execute(update(Notification).where(Notification.user_id == user.id, Notification.read_at.is_(None))
                     .values(read_at=datetime.now(UTC)))
    await db.commit()
    return UnreadCount(count=0)


async def _settings_out(db: AsyncSession, user: User) -> SettingsOut:
    s = await load_settings(db, user.id)
    subs = await db.scalar(select(func.count()).select_from(PushSubscription).where(PushSubscription.user_id == user.id))
    return SettingsOut(kinds=[dict(kind=k, **s[k]) for k in KINDS], subscriptions=subs or 0)


@router.get("/notifications/settings", response_model=SettingsOut)
async def read_settings(user: User = Depends(current_user), db: AsyncSession = Depends(get_session)):
    return await _settings_out(db, user)


@router.put("/notifications/settings", response_model=SettingsOut)
async def write_settings(body: SettingsIn, user: User = Depends(current_user), db: AsyncSession = Depends(get_session)):
    existing = {r.kind: r for r in await db.scalars(select(NotificationSetting).where(NotificationSetting.user_id == user.id))}
    for item in body.kinds:
        row = existing.get(item.kind)
        if row is None:
            db.add(NotificationSetting(user_id=user.id, kind=item.kind, enabled=item.enabled, push=item.push))
        else:
            row.enabled, row.push = item.enabled, item.push
    await db.commit()
    return await _settings_out(db, user)


async def _own(db: AsyncSession, user: User, nid: uuid.UUID) -> Notification:
    n = await db.get(Notification, nid)
    if n is None or n.user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Benachrichtigung nicht gefunden.")
    return n


@router.post("/notifications/{notification_id}/read", response_model=NotificationOut)
async def mark_read(notification_id: uuid.UUID, user: User = Depends(current_user), db: AsyncSession = Depends(get_session)):
    n = await _own(db, user, notification_id)
    if n.read_at is None:
        n.read_at = datetime.now(UTC)
        await db.commit()
    return n


@router.delete("/notifications/{notification_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove(notification_id: uuid.UUID, user: User = Depends(current_user), db: AsyncSession = Depends(get_session)) -> None:
    await db.execute(delete(Notification).where(Notification.id == (await _own(db, user, notification_id)).id))
    await db.commit()


@router.post("/admin/notifications", response_model=AdminMessageOut, status_code=status.HTTP_201_CREATED)
async def admin_message(body: AdminMessageIn, request: Request, admin: User = Depends(require_admin),
                        db: AsyncSession = Depends(get_session)):
    """Mitteilung an alle aktiven oder einzelne Benutzer. Berührt keine Gesundheitsdaten."""
    q = select(User).where(User.is_active.is_(True))
    if body.user_ids is not None:
        q = q.where(User.id.in_(body.user_ids))
    sent = skipped = 0
    for u in await db.scalars(q):
        lang = "en" if (u.locale or "").startswith("en") else "de"
        n = await notify(db, u, "admin_message", body.title, body.body, data=dict(sender="admin"),
                         push_text=nt(lang, "push.admin_message"))
        sent, skipped = (sent + 1, skipped) if n else (sent, skipped + 1)
    await audit(db, "admin.notification_sent", user_id=admin.id, target_type="notification", ip=client_ip(request),
                recipients=sent)
    await db.commit()
    return AdminMessageOut(sent=sent, skipped=skipped)
