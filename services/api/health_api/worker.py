"""arq-Worker. Phase 1: Wartung abgelaufener Sitzungen, Einladungen und Zurücksetzen-Tokens.
Spätere Phasen ergänzen Aggregation, Berichte und KI-Aufgaben."""
from datetime import UTC, datetime, timedelta

from arq import cron
from arq.connections import RedisSettings
from sqlalchemy import delete, or_

from .config import get_settings
from .db import session_maker
from .models import Invitation, PasswordReset, Session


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


class WorkerSettings:
    functions = [cleanup_expired]
    cron_jobs = [cron(cleanup_expired, hour={3}, minute={15})]
    redis_settings = RedisSettings.from_dsn(get_settings().redis_url)
