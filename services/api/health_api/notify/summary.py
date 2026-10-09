"""Wochenrückblick als Mitteilung: montags ab 07:00 (Zeitzone des Benutzers) für die letzte volle Woche, einmal je Woche."""
from datetime import datetime, timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from ..insights import _monday, weekly_summary
from ..models import User
from ..reporting.fmt import fmt_hours, fmt_num, lang_of, tz_of
from ..sharing import Scope
from .service import notify
from .texts import nt


async def send_weekly_summary(db: AsyncSession, user: User, now: datetime) -> int:
    local = now.astimezone(tz_of(user))
    if local.weekday() != 0 or local.hour < 7:
        return 0
    ws = _monday(local.date()) - timedelta(days=7)
    s = await weekly_summary(db, Scope(user=user, viewer=user), ws)
    lang = lang_of(user)
    lines = []
    if s["steps_avg"] is not None:
        lines.append(nt(lang, "weekly_summary.steps", steps=fmt_num(s["steps_avg"], 0)))
    if s["sleep_avg_h"] is not None:
        lines.append(nt(lang, "weekly_summary.sleep", sleep=fmt_hours(s["sleep_avg_h"])))
    if s["workouts"]:
        lines.append(nt(lang, "weekly_summary.workouts", count=s["workouts"], minutes=fmt_num(s["workout_minutes"], 0)))
    if s["resting_hr_avg"] is not None:
        if s["resting_hr_prev"] is not None:
            lines.append(nt(lang, "weekly_summary.hr_prev", hr=fmt_num(s["resting_hr_avg"], 0), prev=fmt_num(s["resting_hr_prev"], 0)))
        else:
            lines.append(nt(lang, "weekly_summary.hr", hr=fmt_num(s["resting_hr_avg"], 0)))
    if not lines:  # keine Daten in der Woche: nichts zu berichten
        return 0
    n = await notify(db, user, "weekly_summary", nt(lang, "weekly_summary.title"), "\n".join(lines), data=s,
                     dedupe_key=f"weekly_summary:{ws.isoformat()}")
    return 1 if n else 0
