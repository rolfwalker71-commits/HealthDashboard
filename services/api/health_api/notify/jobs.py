"""Worker-Aufgaben: geplante Berichte, Zielauswertung, Sync-/Trendhinweise, Aufräumen. Ohne Gesundheitswerte in Logs."""
import logging
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..db import session_maker
from ..models import User
from ..models_notify import Notification, NotificationEvent
from ..reporting.service import run_scheduled
from .checkup import send_checkup
from .goals import evaluate_user_goals
from .summary import send_weekly_summary
from .watch import check_sync, check_trends

log = logging.getLogger("health_api.jobs")
READ_RETENTION_DAYS, ANY_RETENTION_DAYS, EVENT_RETENTION_DAYS = 90, 365, 400


async def _per_user(fn: Callable[[AsyncSession, User, datetime], Awaitable[int]], now: datetime | None) -> int:
    now = now or datetime.now(UTC)
    total = 0
    async with session_maker()() as db:
        ids = list(await db.scalars(select(User.id).where(User.is_active.is_(True))))
    for uid in ids:
        async with session_maker()() as db:
            user = await db.get(User, uid)
            if user is None:
                continue
            try:
                total += await fn(db, user, now)
                await db.commit()
            except Exception as e:  # ein Benutzer darf die anderen nicht blockieren
                await db.rollback()
                log.error("Aufgabe %s fehlgeschlagen (%s)", getattr(fn, "__name__", "?"), type(e).__name__)
    return total


async def run_goal_evaluation(now: datetime | None = None) -> int:
    return await _per_user(evaluate_user_goals, now)


async def run_sync_check(now: datetime | None = None) -> int:
    return await _per_user(check_sync, now)


async def run_trend_check(now: datetime | None = None) -> int:
    return await _per_user(check_trends, now)


async def run_weekly_summary(now: datetime | None = None) -> int:
    return await _per_user(send_weekly_summary, now)


async def run_checkup(now: datetime | None = None) -> int:
    return await _per_user(send_checkup, now)


async def run_scheduled_reports(now: datetime | None = None) -> int:
    async with session_maker()() as db:
        return len(await run_scheduled(db, now))


async def run_notification_cleanup(now: datetime | None = None) -> dict[str, int]:
    now = now or datetime.now(UTC)
    async with session_maker()() as db:
        r1 = await db.execute(delete(Notification).where(
            Notification.read_at.is_not(None), Notification.created_at < now - timedelta(days=READ_RETENTION_DAYS)))
        r2 = await db.execute(delete(Notification).where(Notification.created_at < now - timedelta(days=ANY_RETENTION_DAYS)))
        r3 = await db.execute(delete(NotificationEvent).where(NotificationEvent.created_at < now - timedelta(days=EVENT_RETENTION_DAYS)))
        await db.commit()
    return dict(read=r1.rowcount, old=r2.rowcount, events=r3.rowcount)
