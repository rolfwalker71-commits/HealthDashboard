"""arq-Worker. Phase 1: Wartung abgelaufener Sitzungen, Einladungen und Zurücksetzen-Tokens.
Spätere Phasen ergänzen Aggregation, Berichte und KI-Aufgaben."""
from datetime import UTC, datetime, timedelta

from arq import cron
from arq.connections import RedisSettings
from sqlalchemy import delete, or_

from .config import get_settings
from .db import session_maker
from .models import Invitation, PasswordReset, Session
from .notify import jobs as notify_jobs


async def cleanup_expired(ctx: dict) -> dict[str, int]:
    cutoff = datetime.now(UTC) - timedelta(days=7)  # Schonfrist für Nachvollziehbarkeit
    out: dict[str, int] = {}
    async with session_maker()() as db:
        r = await db.execute(
            delete(Session).where(or_(Session.expires_at < cutoff, Session.revoked_at < cutoff))
        )
        out["sessions"] = r.rowcount
        r = await db.execute(
            delete(Invitation).where(Invitation.expires_at < cutoff, Invitation.accepted_at.is_(None))
        )
        out["invitations"] = r.rowcount
        r = await db.execute(delete(PasswordReset).where(PasswordReset.expires_at < cutoff))
        out["password_resets"] = r.rowcount
        await db.commit()
    return out


async def scheduled_reports(ctx: dict) -> int:
    """Wochenbericht montags früh, Monatsbericht am 1. (je Zeitzone des Benutzers); idempotent."""
    return await notify_jobs.run_scheduled_reports()


async def evaluate_goals(ctx: dict) -> int:
    return await notify_jobs.run_goal_evaluation()


async def check_sync_problems(ctx: dict) -> int:
    return await notify_jobs.run_sync_check()


async def check_trends(ctx: dict) -> int:
    return await notify_jobs.run_trend_check()


async def weekly_summaries(ctx: dict) -> int:
    """Wochenrückblick montags ab 07:00 (je Zeitzone des Benutzers); idempotent je Woche."""
    return await notify_jobs.run_weekly_summary()


async def checkups(ctx: dict) -> int:
    """Check-up als Mitteilung: ab 08:00 Ortszeit, höchstens einmal je Tag und Person."""
    return await notify_jobs.run_checkup()


async def cleanup_notifications(ctx: dict) -> dict[str, int]:
    return await notify_jobs.run_notification_cleanup()


class WorkerSettings:
    functions = [cleanup_expired, scheduled_reports, evaluate_goals, check_sync_problems, check_trends, cleanup_notifications, weekly_summaries, checkups]
    cron_jobs = [
        cron(cleanup_expired, hour={3}, minute={15}),
        cron(cleanup_notifications, hour={3}, minute={30}),
        cron(scheduled_reports, minute={7}),
        cron(evaluate_goals, minute={0, 15, 30, 45}),
        cron(check_sync_problems, minute={20}),
        cron(check_trends, hour={5}, minute={40}),
        cron(weekly_summaries, minute={25}),
        cron(checkups, minute={50}),
    ]
    redis_settings = RedisSettings.from_dsn(get_settings().redis_url)
