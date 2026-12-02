"""Berechnung der Berichtskennzahlen aus den vorhandenen Aggregaten. Fehlende Tage bleiben fehlend (nie 0).
Enthält bewusst keine GPS-Koordinaten und keinen Benutzernamen."""
from collections import defaultdict
from datetime import UTC, date, datetime, time, timedelta
from statistics import mean

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..models import ActivitySummary, DailyAggregate, SyncState, User, Workout, as_utc
from ..origin import merge_workouts, union
from ..routers.analysis import load_series
from ..routers.sleep import load_nights
from ..sleep import regularity
from .fmt import tz_of

Q = "HKQuantityTypeIdentifier"
STEPS, ENERGY, RHR, HRV, WEIGHT = (f"{Q}{n}" for n in ("StepCount", "ActiveEnergyBurned", "RestingHeartRate",
                                                        "HeartRateVariabilitySDNN", "BodyMass"))
FLAT_PCT = 2.0  # unterhalb dieser Veränderung gilt die Richtung als «unverändert»


def _r(v: float | None, n: int = 2) -> float | None:
    return None if v is None else round(v, n)


def _missing(days: set[date], start: date, end: date) -> dict:
    total = (end - start).days + 1
    have = sorted(d for d in days if start <= d <= end)
    have_set = set(have)
    missing = [(start + timedelta(days=i)).isoformat() for i in range(total) if (start + timedelta(days=i)) not in have_set]
    return dict(period_days=total, days_with_data=len(have), missing_days=total - len(have), missing_dates=missing)


def _daily(d: dict[date, float]) -> list[list]:
    return [[k.isoformat(), _r(v, 3)] for k, v in sorted(d.items())]


def _sum_metric(d: dict[date, float], start: date, end: date) -> dict:
    total = sum(d.values()) if d else None
    return dict(total=_r(total), avg_per_day=_r(total / len(d)) if d else None, daily=_daily(d), **_missing(set(d), start, end))


def _avg_metric(d: dict[date, float], start: date, end: date) -> dict:
    vals = [d[k] for k in sorted(d)]
    return dict(mean=_r(mean(vals)) if vals else None, min=_r(min(vals)) if vals else None,
                max=_r(max(vals)) if vals else None, daily=_daily(d), **_missing(set(d), start, end))


def _weight_metric(d: dict[date, float], start: date, end: date) -> dict:
    keys = sorted(d)
    first, last = (d[keys[0]], d[keys[-1]]) if keys else (None, None)
    return dict(first=_r(first), last=_r(last), change=_r(last - first) if len(keys) >= 2 else None,
                mean=_r(mean(d.values())) if d else None, daily=_daily(d), **_missing(set(d), start, end))


async def _workouts(db: AsyncSession, user: User, start: date, end: date) -> dict:
    tz = tz_of(user)
    lo = datetime.combine(start, time.min, tzinfo=tz).astimezone(UTC)
    hi = datetime.combine(end + timedelta(days=1), time.min, tzinfo=tz).astimezone(UTC)
    rows = await db.scalars(select(Workout).where(Workout.user_id == user.id, Workout.start_at >= lo, Workout.start_at < hi))
    by: dict[str, dict] = defaultdict(lambda: dict(count=0, distance_km=0.0, duration_min=0.0, energy_kcal=0.0))
    for w in merge_workouts(rows):
        g = by[w.activity_name]
        g["count"] += 1
        g["distance_km"] += (w.distance_m or 0) / 1000
        g["duration_min"] += (w.duration_s or 0) / 60
        g["energy_kcal"] += w.energy_kcal or 0
    sports = [dict(activity=k, count=v["count"], distance_km=_r(v["distance_km"]), duration_min=_r(v["duration_min"], 1),
                   energy_kcal=_r(v["energy_kcal"], 0)) for k, v in sorted(by.items(), key=lambda kv: (-kv[1]["count"], kv[0]))]
    total = dict(count=sum(s["count"] for s in sports), distance_km=_r(sum(s["distance_km"] for s in sports)),
                 duration_min=_r(sum(s["duration_min"] for s in sports), 1), energy_kcal=_r(sum(s["energy_kcal"] for s in sports), 0))
    return dict(total=total, by_sport=sports)


async def _rings(db: AsyncSession, user: User, start: date, end: date) -> dict:
    rows = list(await db.scalars(select(ActivitySummary).where(
        ActivitySummary.user_id == user.id, ActivitySummary.day >= start, ActivitySummary.day <= end)))

    def hit(v: float | None, goal: float | None) -> bool:
        return v is not None and goal is not None and goal > 0 and v >= goal

    move = [hit(r.active_energy_kcal, r.active_energy_goal) for r in rows]
    ex = [hit(r.exercise_min, r.exercise_goal) for r in rows]
    st = [hit(r.stand_hours, r.stand_goal) for r in rows]
    return dict(move_days=sum(move), exercise_days=sum(ex), stand_days=sum(st),
                all_days=sum(1 for a, b, c in zip(move, ex, st, strict=True) if a and b and c),
                **_missing({r.day for r in rows}, start, end))


async def _sleep(db: AsyncSession, user: User, start: date, end: date) -> dict:
    nights = [n for n in await load_nights(db, user, start, end) if n["asleep_s"] > 0]
    asleep = {n["date"]: n["asleep_s"] / 3600 for n in nights}
    eff = [n["efficiency"] * 100 for n in nights if n.get("efficiency")]
    reg = regularity(nights, tz_of(user), last=400)
    return dict(nights=len(nights), avg_asleep_h=_r(mean(asleep.values())) if asleep else None,
                avg_efficiency=_r(mean(eff), 1) if eff else None, regularity=reg["score"],
                bedtime_sd_min=reg["bedtime_sd_min"], wake_sd_min=reg["wake_sd_min"],
                daily=_daily(asleep), **_missing(set(asleep), start, end))


async def data_as_of(db: AsyncSession, user: User) -> datetime | None:
    v = await db.scalar(select(func.max(SyncState.last_synced_at)).where(SyncState.user_id == user.id))
    return as_utc(v) if v else None


async def compute_core(db: AsyncSession, user: User, start: date, end: date) -> dict:
    steps = await load_series(db, user, STEPS, start, end, "day", "sum")
    energy = await load_series(db, user, ENERGY, start, end, "day", "sum")
    rhr = await load_series(db, user, RHR, start, end, "day", "avg")
    hrv = await load_series(db, user, HRV, start, end, "day", "avg")
    weight = await load_series(db, user, WEIGHT, start, end, "day", "avg")
    return dict(
        steps=_sum_metric(steps, start, end), active_energy=_sum_metric(energy, start, end),
        resting_hr=_avg_metric(rhr, start, end), hrv=_avg_metric(hrv, start, end), weight=_weight_metric(weight, start, end),
        sleep=await _sleep(db, user, start, end), workouts=await _workouts(db, user, start, end),
        rings=await _rings(db, user, start, end),
    )


def headline(core: dict) -> dict[str, tuple[float | None, str]]:
    """Hauptwert je Kennzahl für den Trendvergleich: (Wert, Einheit-Schlüssel)."""
    return {
        "steps": (core["steps"]["avg_per_day"], "u.steps"),
        "active_energy": (core["active_energy"]["avg_per_day"], "u.kcal"),
        "resting_hr": (core["resting_hr"]["mean"], "u.bpm"),
        "hrv": (core["hrv"]["mean"], "u.ms"),
        "weight": (core["weight"]["mean"], "u.kg"),
        "sleep": (core["sleep"]["avg_asleep_h"], "u.h"),
        "workouts": (float(core["workouts"]["total"]["count"]), ""),
    }


def trends(cur: dict, prev: dict) -> list[dict]:
    out = []
    ph = headline(prev)
    for key, (value, unit) in headline(cur).items():
        pv = ph[key][0]
        if key == "workouts":  # «keine Workouts» ist ein Wert (0), keine fehlende Messung
            has_cur, has_prev = True, True
        else:
            has_cur, has_prev = value is not None, pv is not None
        pct = None
        if has_cur and has_prev and pv not in (None, 0):
            pct = round((value - pv) / abs(pv) * 100, 1)  # type: ignore[operator]
        direction = None if pct is None else ("flat" if abs(pct) < FLAT_PCT else ("up" if pct > 0 else "down"))
        out.append(dict(metric=key, current=_r(value) if has_cur else None, previous=_r(pv) if has_prev else None,
                        unit=unit, change_pct=pct, direction=direction))
    return out


def missing_summary(core: dict) -> list[dict]:
    out = []
    for key in ("steps", "active_energy", "resting_hr", "hrv", "weight", "sleep", "rings"):
        m = core[key]
        if m["missing_days"] > 0:
            out.append(dict(metric=key, missing_days=m["missing_days"], days_with_data=m["days_with_data"],
                            period_days=m["period_days"], no_data=m["days_with_data"] == 0))
    return out


async def _sources(db: AsyncSession, user: User, start: date, end: date) -> list[str]:
    """Plattformen, deren Daten im Zeitraum vorliegen (Tageswerte und Trainings)."""
    days = await db.scalars(select(DailyAggregate.origins).where(
        DailyAggregate.user_id == user.id, DailyAggregate.day >= start, DailyAggregate.day <= end).distinct())
    tz = tz_of(user)
    workouts = await db.scalars(select(Workout.origin).where(
        Workout.user_id == user.id, Workout.start_at >= datetime.combine(start, time.min, tzinfo=tz).astimezone(UTC),
        Workout.start_at < datetime.combine(end + timedelta(days=1), time.min, tzinfo=tz).astimezone(UTC)).distinct())
    return union([*days, *workouts])


async def build_report_data(db: AsyncSession, user: User, kind: str, start: date, end: date,
                            prev: tuple[date, date]) -> dict:
    cur = await compute_core(db, user, start, end)
    pre = await compute_core(db, user, prev[0], prev[1])
    asof = await data_as_of(db, user)
    return dict(
        version=1, kind=kind,
        period=dict(start=start.isoformat(), end=end.isoformat(), days=(end - start).days + 1),
        previous_period=dict(start=prev[0].isoformat(), end=prev[1].isoformat()),
        timezone=user.timezone, data_as_of=asof.isoformat() if asof else None,
        metrics=cur, trends=trends(cur, pre), missing=missing_summary(cur),
        sources=await _sources(db, user, start, end),
    )
