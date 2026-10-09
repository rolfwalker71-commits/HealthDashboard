"""Hinweise zu Synchronisation und Importfehlern sowie statistisch auffällige Entwicklungen (neutral formuliert, kein Alarm)."""
from datetime import date, datetime, timedelta
from statistics import mean, pstdev

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..models import Device, SyncError, SyncState, User, as_utc
from ..reporting.fmt import lang_of, tz_of
from ..routers.analysis import load_series
from .service import notify, recent_event
from .texts import nt

STALE_AFTER = timedelta(hours=48)
Q = "HKQuantityTypeIdentifier"
TREND_METRICS = {
    "resting_hr": (f"{Q}RestingHeartRate", "avg"),
    "hrv": (f"{Q}HeartRateVariabilitySDNN", "avg"),
    "weight": (f"{Q}BodyMass", "avg"),
    "sleep": ("virtual:sleep_asleep_h", "avg"),
}
MIN_BASELINE_DAYS, MIN_RECENT_DAYS, Z_LIMIT, MIN_REL_DEV = 20, 4, 2.0, 0.02


async def check_sync(db: AsyncSession, user: User, now: datetime) -> int:
    """sync_problem: letzte erfolgreiche Synchronisation > 48 h bei zuvor aktivem Gerät; import_error: gemeldete Fehler. Je höchstens 1×/Tag."""
    lang = lang_of(user)
    day = now.astimezone(tz_of(user)).date().isoformat()
    sent = 0
    last = await db.scalar(
        select(func.max(SyncState.last_synced_at)).join(Device, Device.id == SyncState.device_id)
        .where(SyncState.user_id == user.id, Device.revoked_at.is_(None)))
    if last is not None and now - as_utc(last) > STALE_AFTER:
        if await notify(db, user, "sync_problem", nt(lang, "sync_problem.title"), nt(lang, "sync_problem.body"),
                        data={}, dedupe_key=f"sync_problem:{day}"):
            sent += 1
    errors = await db.scalar(select(func.count()).select_from(SyncError).where(
        SyncError.user_id == user.id, SyncError.occurred_at >= now - timedelta(days=1)))
    if errors:
        if await notify(db, user, "import_error", nt(lang, "import_error.title"), nt(lang, "import_error.body", count=errors),
                        data=dict(count=errors), dedupe_key=f"import_error:{day}"):
            sent += 1
    return sent


def trend_signal(daily: dict[date, float], today: date) -> dict | None:
    """7-Tage-Mittel gegen 90-Tage-Mittel (die 90 Tage davor), Abweichung in Standardabweichungen der Tageswerte."""
    recent = [v for d, v in daily.items() if today - timedelta(days=6) <= d <= today]
    base = [v for d, v in daily.items() if today - timedelta(days=96) <= d <= today - timedelta(days=7)]
    if len(recent) < MIN_RECENT_DAYS or len(base) < MIN_BASELINE_DAYS:
        return None
    mu, sd = mean(base), pstdev(base)
    if sd <= 0:
        return None
    dev = mean(recent) - mu
    z = dev / sd
    if abs(z) <= Z_LIMIT or abs(dev) < MIN_REL_DEV * abs(mu):
        return None
    return dict(z=z, direction="up" if dev > 0 else "down")


async def check_trends(db: AsyncSession, user: User, now: datetime) -> int:
    lang = lang_of(user)
    today = now.astimezone(tz_of(user)).date()
    sent = 0
    for key, (metric, stat) in TREND_METRICS.items():
        daily = await load_series(db, user, metric, today - timedelta(days=96), today, "day", stat)
        sig = trend_signal(daily, today)
        if sig is None or await recent_event(db, user.id, f"trend:{key}:", 7):
            continue
        iso = today.isocalendar()
        n = await notify(db, user, "trend", nt(lang, "trend.title"), nt(lang, f"trend.{sig['direction']}", metric=nt(lang, f"m.{key}")),
                         data=dict(metric=key, direction=sig["direction"]), dedupe_key=f"trend:{key}:{iso.year}-W{iso.week:02d}")
        if n:
            sent += 1
    return sent

