"""Abgeleitete Auswertungen: Tagesform, Trainingsbelastung, auffällige Zusammenhänge, Wochenrückblick.
Rein statistische Orientierung am eigenen Normalbereich, keine medizinische Beurteilung."""
from collections import defaultdict
from datetime import date, timedelta
from statistics import mean, pstdev

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from .origin import merge_workouts
from .models import User, Workout, as_utc
from .aggregate import user_tz
from .notify.watch import TREND_METRICS, trend_signal
from .routers.analysis import VIRTUAL, load_series
from .sharing import Scope, category_of_type
from .stats import correlation_p_value, pearson

Q = "HKQuantityTypeIdentifier"
BASELINE_DAYS, MIN_BASELINE = 28, 7
# (Schlüssel, Datentyp, Statistik, Richtung (+1 höher ist besser), Gewicht)
FORM_COMPONENTS = [
    ("resting_hr", f"{Q}RestingHeartRate", "avg", -1, 0.30),
    ("hrv", f"{Q}HeartRateVariabilitySDNN", "avg", 1, 0.30),
    ("sleep", "virtual:sleep_asleep_h", "avg", 1, 0.25),
    ("steps", f"{Q}StepCount", "sum", 1, 0.15),
]


def _allowed(scope: Scope, type_id: str) -> bool:
    return scope.allows(category_of_type(type_id))


def today_of(user: User) -> date:
    from datetime import datetime
    return datetime.now(user_tz(user)).date()


async def _form_component(db: AsyncSession, user: User, spec: tuple, day: date, today: date) -> dict | None:
    key, type_id, stat, direction, weight = spec
    daily = await load_series(db, user, type_id, day - timedelta(days=BASELINE_DAYS), day, "day", stat)
    # Schritte des heutigen Tages sind unvollständig: dann gilt der Vortag.
    value_day = day - timedelta(days=1) if key == "steps" and day >= today else day
    cur = daily.get(value_day)
    if cur is None and value_day == day:  # Schlaf und Puls kommen oft erst später am Tag
        value_day = day - timedelta(days=1)
        cur = daily.get(value_day)
    if cur is None:
        return None
    base = [v for d, v in daily.items() if d < value_day]
    if len(base) < MIN_BASELINE:
        return None
    mu = mean(base)
    sd = pstdev(base) or abs(mu) * 0.05
    if sd <= 0:
        return None
    z = (cur - mu) / sd
    signed = max(-2.0, min(2.0, direction * z))
    return dict(key=key, type=type_id, value=cur, baseline=mu, delta_pct=((cur - mu) / mu * 100) if mu else None,
                score=round(50 + 25 * signed), better=signed > 0.25, worse=signed < -0.25, day=value_day.isoformat(), weight=weight)


async def daily_form(db: AsyncSession, scope: Scope, day: date) -> dict:
    """Tagesform 0–100 aus Ruhepuls, HRV, Schlaf und Schritten gegenüber dem eigenen 28-Tage-Mittel (50 = wie üblich)."""
    user = scope.user
    today = today_of(user)
    comps = []
    for spec in FORM_COMPONENTS:
        if not _allowed(scope, spec[1]):
            continue
        c = await _form_component(db, user, spec, day, today)
        if c:
            comps.append(c)
    score = None
    if len(comps) >= 2:
        w = sum(c["weight"] for c in comps)
        score = round(sum(c["score"] * c["weight"] for c in comps) / w)
    return dict(date=day.isoformat(), score=score, components=[{k: v for k, v in c.items() if k != "weight"} for c in comps])


async def trend_signals(db: AsyncSession, scope: Scope, today: date) -> list[dict]:
    out = []
    for key, (metric, stat) in TREND_METRICS.items():
        if not _allowed(scope, metric):
            continue
        sig = trend_signal(await load_series(db, scope.user, metric, today - timedelta(days=96), today, "day", stat), today)
        if sig:
            out.append(dict(metric=key, direction=sig["direction"], z=round(sig["z"], 2)))
    return out


# ---- Trainingsbelastung -------------------------------------------------------------------------------------------

MAX_HR_DEFAULT = 190.0


def workout_load(duration_s: float, avg_hr: float | None) -> float:
    """Grobe Belastungsschätzung: Minuten × (Intensität)² × 2, Intensität = Ø-Puls / 190 (ohne Puls 0,65)."""
    intensity = min(1.0, (avg_hr / MAX_HR_DEFAULT) if avg_hr else 0.65)
    return duration_s / 60 * intensity * intensity * 2


def _monday(d: date) -> date:
    return d - timedelta(days=d.weekday())


def load_status(ratio: float | None) -> str:
    if ratio is None:
        return "unknown"
    return "low" if ratio < 0.8 else "optimal" if ratio <= 1.3 else "high" if ratio <= 1.5 else "very_high"


async def training_load(db: AsyncSession, scope: Scope, weeks: int = 12) -> dict:
    user = scope.user
    tz = user_tz(user)
    today = today_of(user)
    first = _monday(today) - timedelta(weeks=weeks - 1)
    rows = merge_workouts(await db.scalars(select(Workout).where(Workout.user_id == user.id).order_by(Workout.start_at)))
    per_week: dict[date, dict] = {first + timedelta(weeks=i): dict(week=(first + timedelta(weeks=i)).isoformat(), count=0, minutes=0.0,
                                                                      distance_km=0.0, energy_kcal=0.0, load=0.0) for i in range(weeks)}
    day_load: dict[date, float] = defaultdict(float)
    for w in rows:
        d = as_utc(w.start_at).astimezone(tz).date()
        ld = workout_load(w.duration_s, w.avg_hr)
        day_load[d] += ld
        wk = per_week.get(_monday(d))
        if wk:
            wk["count"] += 1
            wk["minutes"] += w.duration_s / 60
            wk["distance_km"] += (w.distance_m or 0) / 1000
            wk["energy_kcal"] += w.energy_kcal or 0
            wk["load"] += ld
    acute = sum(v for d, v in day_load.items() if today - timedelta(days=6) <= d <= today)
    chronic_total = sum(v for d, v in day_load.items() if today - timedelta(days=27) <= d <= today)
    chronic = chronic_total / 4
    has_history = bool(day_load) and min(day_load) <= today - timedelta(days=21)
    ratio = round(acute / chronic, 2) if has_history and chronic > 0 else None
    rest_days = sum(1 for i in range(7) if (today - timedelta(days=i)) not in day_load)
    return dict(weeks=[{**w, "minutes": round(w["minutes"]), "distance_km": round(w["distance_km"], 1), "energy_kcal": round(w["energy_kcal"]),
                        "load": round(w["load"])} for w in per_week.values()],
                acute_load=round(acute), chronic_load=round(chronic), ratio=ratio, status=load_status(ratio), rest_days_7d=rest_days,
                method="estimate")


# ---- Auffällige Zusammenhänge --------------------------------------------------------------------------------------

CORR_CANDIDATES = [
    f"{Q}RestingHeartRate", f"{Q}HeartRateVariabilitySDNN", f"{Q}StepCount", f"{Q}ActiveEnergyBurned", f"{Q}BodyMass",
    f"{Q}VO2Max", f"{Q}WalkingHeartRateAverage", "virtual:sleep_asleep_h", "virtual:sleep_efficiency", "virtual:workout_duration_min",
]
MIN_PAIRS, MIN_ABS_R, MAX_P = 20, 0.4, 0.05


async def correlation_scan(db: AsyncSession, scope: Scope, days: int = 90, limit: int = 8) -> list[dict]:
    user = scope.user
    end = today_of(user)
    start = end - timedelta(days=days)
    series: dict[str, dict[date, float]] = {}
    for t in CORR_CANDIDATES:
        if not _allowed(scope, t):
            continue
        stat = "sum" if t.endswith(("StepCount", "ActiveEnergyBurned")) or VIRTUAL.get(t, {}).get("agg") == "sum" else "avg"
        data = await load_series(db, user, t, start, end, "day", stat)
        if len(data) >= MIN_PAIRS:
            series[t] = data
    found = []
    keys = list(series)
    for i, a in enumerate(keys):
        for b in keys[i + 1:]:
            for lag in (0, 1):
                pairs = [(series[a][d], series[b][d2]) for d in series[a] if (d2 := d + timedelta(days=lag)) in series[b]]
                if len(pairs) < MIN_PAIRS:
                    continue
                x, y = [p[0] for p in pairs], [p[1] for p in pairs]
                r = pearson(x, y)
                if r is None or abs(r) < MIN_ABS_R:
                    continue
                p = correlation_p_value(r, len(pairs))
                if p is None or p > MAX_P:
                    continue
                found.append(dict(a=a, b=b, lag=lag, r=round(r, 2), n=len(pairs), p=round(p, 4)))
    found.sort(key=lambda f: -abs(f["r"]))
    return found[:limit]


# ---- Wochenrückblick -----------------------------------------------------------------------------------------------

async def weekly_summary(db: AsyncSession, scope: Scope, week_start: date) -> dict:
    """Kennzahlen der Woche (Montag bis Sonntag) und Vergleich mit der Vorwoche."""
    user = scope.user
    end = week_start + timedelta(days=6)
    prev_start = week_start - timedelta(days=7)

    async def agg(type_id: str, stat: str, s: date, e: date):
        if not _allowed(scope, type_id):
            return None
        d = await load_series(db, user, type_id, s, e, "day", stat)
        return list(d.values())

    steps = await agg(f"{Q}StepCount", "sum", week_start, end)
    sleep = await agg("virtual:sleep_asleep_h", "avg", week_start, end)
    hr = await agg(f"{Q}RestingHeartRate", "avg", week_start, end)
    hr_prev = await agg(f"{Q}RestingHeartRate", "avg", prev_start, week_start - timedelta(days=1))
    steps_prev = await agg(f"{Q}StepCount", "sum", prev_start, week_start - timedelta(days=1))
    wk = await agg("virtual:workout_duration_min", "sum", week_start, end)
    cnt = await agg("virtual:workout_count", "sum", week_start, end)

    def avg(v):
        return round(mean(v), 1) if v else None

    return dict(week_start=week_start.isoformat(), week_end=end.isoformat(),
                steps_total=round(sum(steps)) if steps else None, steps_avg=round(mean(steps)) if steps else None,
                steps_prev_avg=round(mean(steps_prev)) if steps_prev else None,
                sleep_avg_h=avg(sleep), resting_hr_avg=avg(hr), resting_hr_prev=avg(hr_prev),
                workouts=round(sum(cnt)) if cnt else (0 if wk is not None else None), workout_minutes=round(sum(wk)) if wk else (0 if wk is not None else None))
