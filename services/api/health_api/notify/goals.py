"""Ziele: Periodengrenzen, Fortschritt, Verlauf und Auswertung (Fortschritts- und Erreichungsmeldungen)."""
import logging
from datetime import date, datetime, timedelta
from statistics import mean

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..catalog import types_by_id
from ..models import User, as_utc
from ..models_notify import Goal
from ..reporting.fmt import lang_of, tz_of
from ..routers.analysis import VIRTUAL, load_series
from .service import claim, notify
from .texts import nt

log = logging.getLogger("health_api.goals")
PERIODS = ("day", "week", "month")
HISTORY = {"day": 14, "week": 8, "month": 6}
LEVELS = (80, 50)


def metric_agg(metric: str) -> str | None:
    """sum | avg | latest; None, wenn die Kennzahl für Ziele nicht geeignet ist."""
    if metric in VIRTUAL:
        return VIRTUAL[metric]["agg"]
    agg = (types_by_id().get(metric) or {}).get("aggregation")
    return agg if agg in ("sum", "avg", "latest") else None


def metric_name(metric: str, lang: str) -> str:
    spec = VIRTUAL.get(metric) or types_by_id().get(metric) or {}
    name = spec.get("name") or {}
    return name.get(lang) or name.get("de") or metric


def period_bounds(period: str, today: date) -> tuple[date, date]:
    if period == "week":
        s = today - timedelta(days=today.weekday())
        return s, s + timedelta(days=6)
    if period == "month":
        s = today.replace(day=1)
        nxt = (s + timedelta(days=32)).replace(day=1)
        return s, nxt - timedelta(days=1)
    return today, today


def previous_bounds(period: str, start: date) -> tuple[date, date]:
    return period_bounds(period, start - timedelta(days=1))


def aggregate(values: dict[date, float], agg: str, start: date, end: date) -> float | None:
    vals = {d: v for d, v in values.items() if start <= d <= end}
    if not vals:
        return None
    if agg == "sum":
        return sum(vals.values())
    if agg == "latest":
        return vals[max(vals)]
    return mean(vals.values())


def evaluate(comparison: str, target: float, value: float | None) -> dict:
    """Fortschritt in % (0–100) und «erreicht». Ohne Daten: nicht erreicht, 0 %."""
    if value is None:
        return dict(progress_pct=0.0, achieved=False, has_data=False)
    if comparison == "lte":
        achieved = value <= target
        pct = 100.0 if achieved else (target / value * 100 if value > 0 else 0.0)
    else:
        achieved = value >= target
        pct = value / target * 100 if target > 0 else 100.0
    return dict(progress_pct=round(max(0.0, min(pct, 100.0)), 1), achieved=achieved, has_data=True)


async def goal_values(db: AsyncSession, user: User, goal: Goal, start: date, end: date) -> dict[date, float]:
    agg = metric_agg(goal.metric) or "avg"
    return await load_series(db, user, goal.metric, start, end, "day", "sum" if agg == "sum" else "avg")


def _row(goal: Goal, values: dict[date, float], start: date, end: date) -> dict:
    agg = metric_agg(goal.metric) or "avg"
    v = aggregate(values, agg, start, end)
    return dict(period_start=start, period_end=end, value=None if v is None else round(v, 3), target=goal.target,
                **evaluate(goal.comparison, goal.target, v))


async def goal_progress(db: AsyncSession, user: User, goal: Goal, today: date) -> dict:
    cs, ce = period_bounds(goal.period, today)
    starts = [cs]
    for _ in range(HISTORY[goal.period]):
        starts.append(previous_bounds(goal.period, starts[-1])[0])
    oldest = starts[-1]
    values = await goal_values(db, user, goal, oldest, ce)
    current = _row(goal, values, cs, ce)
    history = [_row(goal, values, s, period_bounds(goal.period, s)[1]) for s in reversed(starts[1:])]
    return dict(id=goal.id, metric=goal.metric, period=goal.period, target=goal.target, comparison=goal.comparison,
                enabled=goal.enabled, created_at=goal.created_at, unit=(VIRTUAL.get(goal.metric) or types_by_id().get(goal.metric) or {}).get("unit"),
                current=current, history=history)


async def _achieved(db: AsyncSession, user: User, goal: Goal, lang: str, label: str, period: str, start: date) -> int:
    """Meldet die Zielerreichung höchstens einmal je Periode und unterdrückt danach Zwischenstände."""
    key = f"goal:{goal.id}:{start.isoformat()}"
    if not await claim(db, user.id, f"{key}:achieved"):
        return 0
    for lvl in LEVELS:
        await claim(db, user.id, f"{key}:p{lvl}")
    n = await notify(db, user, "goal_achieved", nt(lang, "goal_achieved.title"), nt(lang, "goal_achieved.body", goal=label, period=period),
                     data=dict(goal_id=str(goal.id), period_start=start.isoformat()))
    return 1 if n else 0


async def evaluate_user_goals(db: AsyncSession, user: User, now: datetime) -> int:
    """Sendet Fortschritts- und Erreichungsmeldungen (je Periode einmal). Gibt die Zahl neuer Meldungen zurück."""
    lang = lang_of(user)
    today = now.astimezone(tz_of(user)).date()
    sent = 0
    for goal in await db.scalars(select(Goal).where(Goal.user_id == user.id, Goal.enabled.is_(True))):
        if metric_agg(goal.metric) is None:
            continue
        label = metric_name(goal.metric, lang)
        period = nt(lang, f"period.{goal.period}")
        cs, ce = period_bounds(goal.period, today)
        ps, pe = previous_bounds(goal.period, cs)
        created_local = as_utc(goal.created_at).astimezone(tz_of(user)).date()
        values = await goal_values(db, user, goal, ps, ce)

        # Vorherige, abgeschlossene Periode (z. B. «höchstens»-Ziele oder verpasste Meldung); nur wenn das Ziel schon vorher bestand
        if created_local <= ps:
            prev = evaluate(goal.comparison, goal.target, aggregate(values, metric_agg(goal.metric) or "avg", ps, pe))
            if prev["achieved"]:
                sent += await _achieved(db, user, goal, lang, label, period, ps)
        cur = evaluate(goal.comparison, goal.target, aggregate(values, metric_agg(goal.metric) or "avg", cs, ce))
        if goal.comparison != "gte" or not cur["has_data"]:
            continue  # «höchstens»-Ziele sind erst am Periodenende entschieden
        if cur["achieved"]:
            sent += await _achieved(db, user, goal, lang, label, period, cs)
            continue
        for lvl in LEVELS:
            if cur["progress_pct"] >= lvl:
                key = f"goal:{goal.id}:{cs.isoformat()}"
                fresh = await claim(db, user.id, f"{key}:p{lvl}")
                for lo in LEVELS:
                    if lo < lvl:
                        await claim(db, user.id, f"{key}:p{lo}")
                if fresh and await notify(db, user, "goal_progress", nt(lang, "goal_progress.title"),
                                          nt(lang, "goal_progress.body", pct=lvl, goal=label, period=period),
                                          data=dict(goal_id=str(goal.id), level=lvl, period_start=cs.isoformat())):
                    sent += 1
                break
    return sent
