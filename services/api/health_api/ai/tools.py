"""Freigegebene Werkzeuge der KI. Sie sind serverseitig fest an den angemeldeten Benutzer gebunden:
`ctx.user` kommt aus der Sitzung, NIE aus den Argumenten des Modells. Es gibt kein freies SQL; jedes Werkzeug
ruft feste, parametrisierte Abfragen auf. Argumente werden streng geprüft (unbekannte Argumente, auch `user_id`,
werden abgelehnt), die Ergebnisgrösse ist begrenzt, Fehler kommen als Werkzeugergebnis zurück."""
import json
import logging
import re
from collections import defaultdict
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time, timedelta
from statistics import mean
from typing import Any

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..aggregate import user_tz
from ..catalog import load_catalog, types_by_id
from ..checkup import ADVICE as CHECKUP_ADVICE
from ..checkup import BY_KEY, build_checkup
from ..checkup import METRICS as CHECKUP_METRICS
from ..insights import FORM_COMPONENTS, _monday, daily_form, training_load, trend_signals, weekly_summary
from ..models import ActivitySummary, HealthSample, User, Workout, as_utc
from ..notify.watch import TREND_METRICS
from ..routers.analysis import VIRTUAL, load_series
from ..routers.sleep import load_nights
from ..seriesutil import BUCKETS, bucket_start
from ..sharing import WORKOUT, Scope
from ..sleep import regularity
from ..stats import correlation_p_value, describe, linear_trend, pearson, spearman

log = logging.getLogger("health_api.ai.tools")

MAX_RANGE_DAYS = 5 * 366
MAX_POINTS = 400
MAX_WORKOUTS = 50
MAX_NIGHTS = 60
MAX_RESULT_CHARS = 40_000
STATS = ["avg", "sum", "min", "max"]
SUPPORTED_KINDS = ("quantity", "category")
CAUSATION_NOTE = {
    "de": "Eine Korrelation beschreibt nur einen statistischen Zusammenhang und beweist keine Ursache.",
    "en": "A correlation only describes a statistical association and does not prove causation.",
}


STATISTICAL_NOTE = {
    "de": "Statistische Orientierung am eigenen Normalbereich, keine medizinische Beurteilung.",
    "en": "Statistical orientation relative to the user's own normal range, not a medical assessment.",
}


class ToolError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass
class ToolContext:
    db: AsyncSession
    user: User
    sensitive: bool = False
    lang: str = "de"
    today: date | None = None
    trace: list[dict] = field(default_factory=list)

    @property
    def tz(self):
        return user_tz(self.user)

    def today_local(self) -> date:
        return self.today or datetime.now(UTC).astimezone(self.tz).date()


# ---------- Argument-Schema ----------

def _p(type_: str, description: str, *, required: bool = False, enum: list[str] | None = None,
       minimum: int | None = None, maximum: int | None = None) -> dict:
    return dict(type=type_, description=description, required=required, enum=enum, minimum=minimum, maximum=maximum)


def _json_schema(params: dict[str, dict]) -> dict:
    props: dict[str, Any] = {}
    for k, p in params.items():
        if p["type"] == "date":
            s: dict[str, Any] = {"type": "string", "description": p["description"] + " (YYYY-MM-DD)", "pattern": r"^\d{4}-\d{2}-\d{2}$"}
        elif p["type"] == "strings":
            s = {"type": "array", "items": {"type": "string"}, "description": p["description"], "maxItems": 10}
        else:
            s = {"type": p["type"], "description": p["description"]}
            if p["enum"]:
                s["enum"] = p["enum"]
            if p["minimum"] is not None:
                s["minimum"] = p["minimum"]
            if p["maximum"] is not None:
                s["maximum"] = p["maximum"]
        props[k] = s
    return {"type": "object", "properties": props, "required": [k for k, p in params.items() if p["required"]],
            "additionalProperties": False}


def validate_args(params: dict[str, dict], args: Any) -> dict[str, Any]:
    if not isinstance(args, dict) or args.get("_invalid_json"):
        raise ToolError("invalid_argument", "Arguments must be a JSON object.")
    unknown = sorted(set(args) - set(params))
    if unknown:
        raise ToolError("invalid_argument", f"Unknown argument(s): {', '.join(map(str, unknown))[:100]}. Allowed: {', '.join(params)}.")
    out: dict[str, Any] = {}
    for k, p in params.items():
        v = args.get(k)
        if v is None:
            if p["required"]:
                raise ToolError("invalid_argument", f"Missing required argument: {k}.")
            continue
        t = p["type"]
        if t == "date":
            if not isinstance(v, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", v):
                raise ToolError("invalid_argument", f"{k} must be a date YYYY-MM-DD.")
            try:
                v = date.fromisoformat(v)
            except ValueError:
                raise ToolError("invalid_argument", f"{k} is not a valid date.") from None
        elif t == "string":
            if not isinstance(v, str) or not (0 < len(v) <= 200):
                raise ToolError("invalid_argument", f"{k} must be a non-empty string (max. 200 characters).")
            if p["enum"] and v not in p["enum"]:
                raise ToolError("invalid_argument", f"{k} must be one of: {', '.join(p['enum'])}.")
        elif t == "integer":
            if isinstance(v, str) and v.lstrip("-").isdigit():
                v = int(v)
            if not isinstance(v, int) or isinstance(v, bool):
                raise ToolError("invalid_argument", f"{k} must be an integer.")
            if (p["minimum"] is not None and v < p["minimum"]) or (p["maximum"] is not None and v > p["maximum"]):
                raise ToolError("invalid_argument", f"{k} must be between {p['minimum']} and {p['maximum']}.")
        elif t == "number":
            if not isinstance(v, (int, float)) or isinstance(v, bool) or v < 0 or v > 100_000:
                raise ToolError("invalid_argument", f"{k} must be a non-negative number.")
        elif t == "strings":
            if not isinstance(v, list) or not (0 < len(v) <= 10) or not all(isinstance(x, str) and 0 < len(x) <= 200 for x in v):
                raise ToolError("invalid_argument", f"{k} must be a list of 1 to 10 strings.")
        out[k] = v
    return out


def period(ctx: ToolContext, a: dict, from_key: str = "from", to_key: str = "to", default_days: int = 90) -> tuple[date, date]:
    end = a.get(to_key) or ctx.today_local()
    start = a.get(from_key) or end - timedelta(days=default_days - 1)
    if start > end:
        raise ToolError("invalid_argument", f"{from_key} must not be after {to_key}.")
    if (end - start).days > MAX_RANGE_DAYS:
        raise ToolError("invalid_argument", "The date range may be at most 5 years.")
    return start, end


# ---------- Typen auflösen und freigeben ----------

def resolve_type(ctx: ToolContext, raw: str) -> str:
    """Wandelt ID, Kurzform oder Anzeigename in eine Katalog-ID um und prüft die Freigabe."""
    cat = types_by_id()
    t = raw.strip()
    if t in VIRTUAL:
        return t
    cands = [t, f"HKQuantityTypeIdentifier{t}", f"HKCategoryTypeIdentifier{t}"]
    found = next((c for c in cands if c in cat), None)
    if found is None:
        low = t.lower()
        found = next((i for i, s in cat.items() if low in (s["name"]["de"].lower(), s["name"]["en"].lower())), None)
    if found is None:
        v = next((i for i, s in VIRTUAL.items() if t.lower() in (s["name"]["de"].lower(), s["name"]["en"].lower(), i.split(":")[1])), None)
        if v:
            return v
        raise ToolError("unknown_type", f"Unknown metric '{t[:60]}'. Use list_available_metrics to see valid ids.")
    spec = cat[found]
    if spec.get("sync") == "local_only" or spec.get("kind") == "clinical":
        raise ToolError("not_available", "Clinical records are never available to the assistant.")
    if spec["sensitive"] and not ctx.sensitive:
        raise ToolError("not_released", "Not released: this is sensitive data and the user did not consent to share sensitive data "
                                        "with the assistant. Tell the user they can enable it in the AI settings.")
    if spec["kind"] not in SUPPORTED_KINDS:
        raise ToolError("not_available", "This data type is not available as a time series.")
    return found


def default_stat(type_: str) -> str:
    agg = VIRTUAL[type_]["agg"] if type_ in VIRTUAL else (types_by_id().get(type_) or {}).get("aggregation")
    return "sum" if agg == "sum" else "avg"


def unit_of(type_: str) -> str | None:
    return (VIRTUAL.get(type_) or types_by_id().get(type_) or {}).get("unit")


def name_of(type_: str, lang: str) -> str:
    return ((VIRTUAL.get(type_) or types_by_id().get(type_) or {}).get("name") or {}).get(lang, type_)


def _r(v: float | None, digits: int = 3) -> float | None:
    return None if v is None else round(v, digits)


def _expected_intervals(start: date, end: date, interval: str) -> int:
    return len({bucket_start(start + timedelta(days=i), interval) for i in range((end - start).days + 1)})


async def _series(ctx: ToolContext, a: dict, key: str = "type") -> tuple[str, str, str, date, date, dict[date, float]]:
    t = resolve_type(ctx, a[key])
    stat = a.get("statistic") or default_stat(t)
    interval = a.get("interval") or "day"
    start, end = period(ctx, a)
    data = await load_series(ctx.db, ctx.user, t, start, end, interval, stat)
    return t, stat, interval, start, end, data


# ---------- Werkzeuge ----------

async def list_available_metrics(ctx: ToolContext, a: dict) -> dict:
    cat = types_by_id()
    rows = (await ctx.db.execute(
        select(HealthSample.type, func.count(), func.min(HealthSample.start_at), func.max(HealthSample.end_at))
        .where(HealthSample.user_id == ctx.user.id).group_by(HealthSample.type))).all()
    tz = ctx.tz
    metrics, hidden = [], 0
    for t, n, first, last in sorted(rows, key=lambda r: r[0]):
        spec = cat.get(t)
        if not spec or spec.get("kind") not in SUPPORTED_KINDS or spec.get("sync") == "local_only":
            continue
        if a.get("group") and spec["group"] != a["group"]:
            continue
        if spec["sensitive"] and not ctx.sensitive:
            hidden += 1
            continue
        metrics.append(dict(type=t, name=spec["name"][ctx.lang], unit=spec.get("unit"), aggregation=spec["aggregation"],
                            group=spec["group"], samples=n, first=as_utc(first).astimezone(tz).date().isoformat(),
                            last=as_utc(last).astimezone(tz).date().isoformat()))
    derived = []
    if any(r[0] == "HKCategoryTypeIdentifierSleepAnalysis" for r in rows):
        derived += [dict(type=k, name=v["name"][ctx.lang], unit=v["unit"]) for k, v in VIRTUAL.items() if k.startswith("virtual:sleep")]
    w = (await ctx.db.execute(select(func.count(), func.min(Workout.start_at), func.max(Workout.start_at))
                              .where(Workout.user_id == ctx.user.id))).one()
    if w[0]:
        derived += [dict(type=k, name=v["name"][ctx.lang], unit=v["unit"]) for k, v in VIRTUAL.items() if k.startswith("virtual:workout")]
    rings = await ctx.db.scalar(select(func.count()).select_from(ActivitySummary).where(ActivitySummary.user_id == ctx.user.id))
    out: dict[str, Any] = dict(
        metrics=metrics[:200], derived_metrics=derived,
        workouts=dict(count=w[0], first=as_utc(w[1]).astimezone(tz).date().isoformat() if w[0] else None,
                      last=as_utc(w[2]).astimezone(tz).date().isoformat() if w[0] else None),
        activity_ring_days=rings or 0, today=ctx.today_local().isoformat(),
        note="Only metrics with stored data are listed. Metrics not listed have no data (missing, not zero).")
    if hidden:
        out["sensitive_data_not_released"] = True
    out["groups"] = sorted({m["group"] for m in metrics})
    return out


async def get_latest(ctx: ToolContext, a: dict) -> dict:
    out = []
    for raw in a["types"]:
        try:
            t = resolve_type(ctx, raw)
        except ToolError as e:
            out.append(dict(type=raw[:80], available=False, error=e.code, message=e.message))
            continue
        if t in VIRTUAL:
            out.append(dict(type=t, available=False, error="invalid_argument", message="Use get_series for derived metrics."))
            continue
        row = await ctx.db.scalar(select(HealthSample).where(HealthSample.user_id == ctx.user.id, HealthSample.type == t)
                                  .order_by(HealthSample.end_at.desc()).limit(1))
        if row is None:
            out.append(dict(type=t, name=name_of(t, ctx.lang), available=False, message="No data stored (missing)."))
        else:
            out.append(dict(type=t, name=name_of(t, ctx.lang), available=True, value=_r(row.value), unit=row.unit or unit_of(t),
                            category_value=row.category_value, at=as_utc(row.end_at).astimezone(ctx.tz).isoformat(timespec="minutes"),
                            source=row.source_name))
    return dict(latest=out)


async def get_series(ctx: ToolContext, a: dict) -> dict:
    t, stat, interval, start, end, data = await _series(ctx, a)
    keys = sorted(data)
    truncated = len(keys) > MAX_POINTS
    keys = keys[-MAX_POINTS:]
    out = dict(type=t, name=name_of(t, ctx.lang), unit=unit_of(t), statistic=stat, interval=interval, **{"from": start.isoformat(), "to": end.isoformat()},
               count=len(keys), points=[dict(date=k.isoformat(), value=_r(data[k])) for k in keys],
               note="Intervals without data are omitted (missing, not zero).")
    if truncated:
        out["truncated"] = True
        out["note"] += f" Only the latest {MAX_POINTS} points are shown; use a coarser interval for longer ranges."
    return out


async def get_stats(ctx: ToolContext, a: dict) -> dict:
    t, stat, interval, start, end, data = await _series(ctx, a)
    keys = sorted(data)
    d = describe([data[k] for k in keys])
    trend = linear_trend([data.get(start_k) for start_k in _grid(keys, interval)])
    half = len(keys) // 2
    first, second = [data[k] for k in keys[:half]], [data[k] for k in keys[half:]]
    change = None
    if first and second and mean(first) != 0:
        change = (mean(second) - mean(first)) / abs(mean(first))
    return dict(type=t, name=name_of(t, ctx.lang), unit=unit_of(t), statistic=stat, interval=interval,
                **{"from": start.isoformat(), "to": end.isoformat()},
                intervals_with_data=len(keys), intervals_in_range=_expected_intervals(start, end, interval),
                n=d["n"], min=_r(d["min"]), max=_r(d["max"]), mean=_r(d["mean"]), median=_r(d["median"]), sum=_r(d["sum"]),
                stddev=_r(d["stddev"]), first_interval=keys[0].isoformat() if keys else None,
                last_interval=keys[-1].isoformat() if keys else None,
                trend=dict(slope_per_interval=_r(trend["slope"], 4), estimated_total_change=_r(trend["change"]), r2=_r(trend["r2"]),
                           second_half_vs_first_half_change_ratio=_r(change, 4),
                           note="Linear trend, descriptive only. Low r2 means the trend explains little; few data points make it uncertain."),
                note="Intervals without data are missing, not zero.")


def _grid(keys: list[date], interval: str) -> list[date]:
    """Vollständiges Raster zwischen erstem und letztem Intervall (fehlende bleiben leer)."""
    if not keys:
        return []
    step = {"day": timedelta(days=1), "week": timedelta(days=7)}.get(interval)
    out, k = [], keys[0]
    while k <= keys[-1] and len(out) < 4000:
        out.append(k)
        if step:
            k += step
        elif interval == "month":
            k = (k.replace(day=28) + timedelta(days=4)).replace(day=1)
        else:
            k = k.replace(year=k.year + 1)
    return out


async def get_correlation(ctx: ToolContext, a: dict) -> dict:
    ta, tb = resolve_type(ctx, a["type_a"]), resolve_type(ctx, a["type_b"])
    interval = a.get("interval") or "day"
    start, end = period(ctx, a)
    lag = a.get("lag", 0)
    da = await load_series(ctx.db, ctx.user, ta, start, end, interval, default_stat(ta))
    db_ = await load_series(ctx.db, ctx.user, tb, start, end, interval, default_stat(tb))
    step = timedelta(days={"day": 1, "week": 7, "month": 30, "year": 365}[interval] * lag)
    pairs = [(da[k], db_[k + step]) for k in sorted(da) if (k + step) in db_]
    base = dict(type_a=ta, type_b=tb, interval=interval, lag=lag, pairs=len(pairs), **{"from": start.isoformat(), "to": end.isoformat()},
                note=CAUSATION_NOTE[ctx.lang])
    if len(pairs) < 5:
        return dict(**base, enough_data=False, message="Fewer than 5 overlapping intervals: no reliable correlation possible.")
    x, y = [p[0] for p in pairs], [p[1] for p in pairs]
    r = pearson(x, y)
    return dict(**base, enough_data=True, pearson=_r(r, 4), spearman=_r(spearman(x, y), 4),
                p_value=_r(correlation_p_value(r, len(pairs)), 5) if r is not None else None)


async def compare_periods(ctx: ToolContext, a: dict) -> dict:
    t = resolve_type(ctx, a["type"])
    stat = a.get("statistic") or default_stat(t)
    res = {}
    for label in ("a", "b"):
        s, e = period(ctx, a, f"{label}_from", f"{label}_to")
        if f"{label}_from" not in a or f"{label}_to" not in a:
            raise ToolError("invalid_argument", "a_from, a_to, b_from and b_to are required.")
        vals = list((await load_series(ctx.db, ctx.user, t, s, e, "day", stat)).values())
        days = (e - s).days + 1
        res[label] = dict(**{"from": s.isoformat(), "to": e.isoformat()}, days_in_period=days, days_with_data=len(vals),
                          mean_per_day=_r(mean(vals)) if vals else None, total=_r(sum(vals)) if vals else None,
                          min=_r(min(vals)) if vals else None, max=_r(max(vals)) if vals else None)
    ma, mb = res["a"]["mean_per_day"], res["b"]["mean_per_day"]
    diff = None
    if ma is not None and mb is not None:
        diff = dict(mean_per_day_change=_r(mb - ma), mean_per_day_change_pct=_r((mb - ma) / abs(ma) * 100, 1) if ma else None)
    return dict(type=t, name=name_of(t, ctx.lang), unit=unit_of(t), statistic=stat, period_a=res["a"], period_b=res["b"],
                change_b_vs_a=diff,
                note="Compare means per day with data; periods of different length or with many missing days are only roughly comparable. "
                     "'total' is meaningful for cumulative metrics (e.g. steps) only.")


def _day_bounds(ctx: ToolContext, start: date | None, end: date | None):
    tz = ctx.tz
    lo = datetime.combine(start, time.min, tzinfo=tz).astimezone(UTC) if start else None
    hi = datetime.combine(end + timedelta(days=1), time.min, tzinfo=tz).astimezone(UTC) if end else None
    return lo, hi


def _workout_query(ctx: ToolContext, a: dict, start: date, end: date):
    lo, hi = _day_bounds(ctx, start, end)
    q = select(Workout).where(Workout.user_id == ctx.user.id, Workout.start_at >= lo, Workout.start_at < hi)
    if a.get("activity"):
        q = q.where(func.lower(Workout.activity_name) == a["activity"].strip().lower())
    return q


async def get_workouts_summary(ctx: ToolContext, a: dict) -> dict:
    start, end = period(ctx, a, default_days=365)
    group = a.get("group") or "none"
    tz = ctx.tz
    acc: dict[tuple[str, str], dict] = defaultdict(lambda: dict(count=0, duration_min=0.0, distance_km=0.0, energy_kcal=0.0, ascent_m=0.0))
    for w in await ctx.db.scalars(_workout_query(ctx, a, start, end)):
        d = as_utc(w.start_at).astimezone(tz).date()
        key = "all" if group == "none" else bucket_start(d, group).isoformat()
        x = acc[(key, w.activity_name)]
        x["count"] += 1
        x["duration_min"] += w.duration_s / 60
        x["distance_km"] += (w.distance_m or 0) / 1000
        x["energy_kcal"] += w.energy_kcal or 0
        x["ascent_m"] += w.elevation_gain_m or 0
    rows = [dict(period=k[0], activity=k[1], **{f: _r(v, 1) for f, v in val.items()}) for k, val in sorted(acc.items())]
    totals: dict[str, dict] = defaultdict(lambda: dict(count=0, duration_min=0.0, distance_km=0.0, energy_kcal=0.0, ascent_m=0.0))
    for r in rows:
        for f in ("count", "duration_min", "distance_km", "energy_kcal", "ascent_m"):
            totals[r["activity"]][f] += r[f]
    out: dict[str, Any] = dict(**{"from": start.isoformat(), "to": end.isoformat()}, group=group,
                               totals=[dict(activity=k, **{f: _r(v, 1) for f, v in val.items()}) for k, val in sorted(totals.items())],
                               rows=rows[-MAX_POINTS:], note="Distance only counts workouts that recorded a distance.")
    if len(rows) > MAX_POINTS:
        out["truncated"] = True
    if not rows:
        names = (await ctx.db.scalars(select(Workout.activity_name).where(Workout.user_id == ctx.user.id).distinct().limit(50))).all()
        out["available_activities"] = sorted(names)
        out["message"] = "No matching workouts in this period (missing data, not zero)."
    return out


async def list_workouts(ctx: ToolContext, a: dict) -> dict:
    start, end = period(ctx, a, default_days=90)
    q = _workout_query(ctx, a, start, end)
    if a.get("min_distance_km") is not None:
        q = q.where(Workout.distance_m >= a["min_distance_km"] * 1000)
    limit = a.get("limit", 20)
    rows = list(await ctx.db.scalars(q.order_by(Workout.start_at.desc()).limit(limit + 1)))
    items = []
    for w in rows[:limit]:
        item = dict(start=as_utc(w.start_at).astimezone(ctx.tz).isoformat(timespec="minutes"), activity=w.activity_name,
                    duration_min=_r(w.duration_s / 60, 1), distance_km=_r((w.distance_m or 0) / 1000, 2) if w.distance_m else None,
                    energy_kcal=_r(w.energy_kcal, 0), ascent_m=_r(w.elevation_gain_m, 0), avg_hr=_r(w.avg_hr, 0), max_hr=_r(w.max_hr, 0),
                    indoor=w.indoor)
        if ctx.sensitive:
            item["has_gps_route"] = w.has_route
        items.append(item)
    out: dict[str, Any] = dict(**{"from": start.isoformat(), "to": end.isoformat()}, count=len(items), workouts=items, newest_first=True)
    if len(rows) > limit:
        out["more_available"] = True
    return out


async def get_sleep_summary(ctx: ToolContext, a: dict) -> dict:
    start, end = period(ctx, a, default_days=30)
    ns = await load_nights(ctx.db, ctx.user, start, end)

    def h(v: float | None) -> float | None:
        return _r(v / 3600, 2) if v is not None else None

    def avg(key: str) -> float | None:
        vals = [n[key] for n in ns if n.get(key)]
        return mean(vals) if vals else None

    with_data = [n for n in ns if n["asleep_s"] > 0]
    nights = [dict(date=n["date"].isoformat(), asleep_h=h(n["asleep_s"]), deep_h=h(n["deep_s"]), rem_h=h(n["rem_s"]), core_h=h(n["core_s"]),
                   awake_h=h(n["awake_s"]), efficiency=_r(n["efficiency"], 3),
                   sleep_start=as_utc(n["sleep_start"]).astimezone(ctx.tz).isoformat(timespec="minutes") if n.get("sleep_start") else None,
                   wake=as_utc(n["wake"]).astimezone(ctx.tz).isoformat(timespec="minutes") if n.get("wake") else None)
              for n in ns[-MAX_NIGHTS:]]
    out = dict(**{"from": start.isoformat(), "to": end.isoformat()}, nights_with_data=len(with_data),
               avg=dict(asleep_h=h(avg("asleep_s")), deep_h=h(avg("deep_s")), rem_h=h(avg("rem_s")), core_h=h(avg("core_s")),
                        efficiency=_r(avg("efficiency"), 3)),
               regularity=regularity(ns, ctx.tz), nights=nights,
               note="Nights without sleep data are missing, not zero. Sleep stages depend on the recording device.")
    if len(ns) > MAX_NIGHTS:
        out["nights_truncated_to_latest"] = MAX_NIGHTS
    return out


async def get_activity_rings(ctx: ToolContext, a: dict) -> dict:
    start, end = period(ctx, a, default_days=30)
    rows = list(await ctx.db.scalars(select(ActivitySummary).where(
        ActivitySummary.user_id == ctx.user.id, ActivitySummary.day >= start, ActivitySummary.day <= end).order_by(ActivitySummary.day)))

    def closed(v: float | None, goal: float | None) -> bool | None:
        return None if v is None or not goal else v >= goal

    days = [dict(date=r.day.isoformat(), move_kcal=_r(r.active_energy_kcal, 0), move_goal=_r(r.active_energy_goal, 0),
                 exercise_min=_r(r.exercise_min, 0), exercise_goal=_r(r.exercise_goal, 0), stand_hours=_r(r.stand_hours, 0),
                 stand_goal=_r(r.stand_goal, 0)) for r in rows]
    summary = dict(days_with_data=len(rows),
                   move_closed=sum(1 for r in rows if closed(r.active_energy_kcal, r.active_energy_goal)),
                   exercise_closed=sum(1 for r in rows if closed(r.exercise_min, r.exercise_goal)),
                   stand_closed=sum(1 for r in rows if closed(r.stand_hours, r.stand_goal)),
                   all_closed=sum(1 for r in rows if all(closed(v, g) for v, g in (
                       (r.active_energy_kcal, r.active_energy_goal), (r.exercise_min, r.exercise_goal), (r.stand_hours, r.stand_goal)))))
    out: dict[str, Any] = dict(**{"from": start.isoformat(), "to": end.isoformat()}, summary=summary, days=days[-MAX_POINTS:],
                               note="Days without data are missing, not zero.")
    if len(days) > MAX_POINTS:
        out["truncated"] = True
    return out


# ---------- Auswertungen (insights.py): Tagesform, Trainingsbelastung, Wochenrückblick ----------

_WEEKLY_TYPES = ["HKQuantityTypeIdentifierStepCount", "virtual:sleep_asleep_h", "HKQuantityTypeIdentifierRestingHeartRate",
                 "virtual:workout_duration_min", "virtual:workout_count"]


def _own_scope(ctx: ToolContext) -> Scope:
    """Zugriffsbereich der Auswertungen: immer nur die eigenen Daten des angemeldeten Benutzers (nie eine Familienfreigabe)."""
    return Scope(user=ctx.user, viewer=ctx.user)


def _require_released(ctx: ToolContext, type_ids: list[str]) -> None:
    """Sicherung: Die Auswertungen nutzen nur nicht sensible Reihen. Käme einmal eine sensible dazu, fliesst sie nur mit Zustimmung."""
    cat = types_by_id()
    if not ctx.sensitive and any((cat.get(t) or {}).get("sensitive") for t in type_ids):
        raise ToolError("not_released", "Not released: this evaluation contains sensitive data and the user did not consent to share "
                                        "sensitive data with the assistant. Tell the user they can enable it in the AI settings.")


async def get_daily_form(ctx: ToolContext, a: dict) -> dict:
    _require_released(ctx, [c[1] for c in FORM_COMPONENTS] + [m for m, _ in TREND_METRICS.values()])
    scope = _own_scope(ctx)
    day = a.get("date") or ctx.today_local()
    cur = await daily_form(ctx.db, scope, day)
    prev = await daily_form(ctx.db, scope, day - timedelta(days=1))
    components = [dict(metric=c["key"], name=name_of(c["type"], ctx.lang), unit=unit_of(c["type"]), value_day=c["day"],
                       value=_r(c["value"], 1), baseline_28d=_r(c["baseline"], 1), delta_pct=_r(c["delta_pct"], 1),
                       score=c["score"], better_than_usual=c["better"], worse_than_usual=c["worse"]) for c in cur["components"]]
    out: dict[str, Any] = dict(
        date=cur["date"], score=cur["score"], previous_day_score=prev["score"], components=components,
        trend_signals=await trend_signals(ctx.db, scope, day),
        scale="0-100; 50 = as usual compared with the user's own 28-day average, higher = better than usual. "
              "Components: resting heart rate (lower is better), HRV, sleep, steps.",
        trend_note="trend_signals compare the last 7 days with the 90 days before; direction up/down, z in standard deviations.",
        note=STATISTICAL_NOTE[ctx.lang])
    if cur["score"] is None:
        out["message"] = ("Not enough data for a daily form score: at least 2 components with a 7-day baseline are needed "
                          "(missing data, not zero).")
    return out


async def get_health_checkup(ctx: ToolContext, a: dict) -> dict:
    _require_released(ctx, [m.type for m in CHECKUP_METRICS])
    res = await build_checkup(ctx.db, _own_scope(ctx), ctx.today_local())
    for f in res["findings"]:
        f["metrics"] = [name_of(BY_KEY[k].type, ctx.lang) for k in f["metrics"] if k in BY_KEY]
        f["advice"] = [dict(key=k, hint=CHECKUP_ADVICE[k]) for k in f["advice"] if k in CHECKUP_ADVICE]
        if f["id"].startswith("gap:"):
            f["evidence"]["metric"] = name_of(BY_KEY[f["id"].split(":", 1)[1]].type, ctx.lang)
    res.pop("note", None)
    return dict(
        **res,
        explanation="findings are sorted by severity (attention > notice > info > positive). kind trend_* compares the last days "
                    "with the user's own earlier normal range (evidence: recent, baseline, delta_pct, z); reference_* are general "
                    "adult guideline values; pattern combines several areas; event counts device-detected events in 30 days; "
                    "data_gap means no recent data. areas gives a status per area (ok, notice, attention, no_data). "
                    "see_doctor=true means: recommend a medical check calmly, without alarming. Missing data is missing, not zero.",
        note=STATISTICAL_NOTE[ctx.lang])


async def get_training_load(ctx: ToolContext, a: dict) -> dict:
    scope = _own_scope(ctx)
    scope.require(WORKOUT)
    weeks = a.get("weeks", 8)
    res = await training_load(ctx.db, scope, weeks)
    out: dict[str, Any] = dict(
        **res, weeks_shown=weeks,
        explanation="load is a rough estimate from workout duration and average heart rate (arbitrary units). acute_load = last 7 "
                    "days, chronic_load = average weekly load of the last 28 days, ratio = acute/chronic. status: low (<0.8), "
                    "optimal (0.8-1.3), high (1.3-1.5), very_high (>1.5), unknown (less than 3 weeks of history or no load).",
        note=STATISTICAL_NOTE[ctx.lang])
    if not any(w["count"] for w in res["weeks"]):
        out["message"] = "No workouts in the shown weeks (missing data, not zero)."
    return out


async def get_weekly_summary(ctx: ToolContext, a: dict) -> dict:
    _require_released(ctx, _WEEKLY_TYPES)
    ws = a.get("week_start") or (_monday(ctx.today_local()) - timedelta(days=7))
    if ws.weekday() != 0:
        raise ToolError("invalid_argument", "week_start must be a Monday (YYYY-MM-DD).")
    res = await weekly_summary(ctx.db, _own_scope(ctx), ws)
    return dict(**res, units=dict(steps="count", sleep="h", resting_hr="count/min", workout_minutes="min"),
                previous_week_start=(ws - timedelta(days=7)).isoformat(),
                note="Week = Monday to Sunday; *_prev values are from the previous week. null means no data (missing, not zero). "
                     + STATISTICAL_NOTE[ctx.lang])


# ---------- Register ----------

@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    params: dict[str, dict]
    handler: Callable[[ToolContext, dict], Awaitable[dict]]


_RANGE = {"from": _p("date", "Start date, inclusive (default: 90 days before 'to')"), "to": _p("date", "End date, inclusive (default: today)")}
_INTERVAL = _p("string", "Aggregation interval (default day)", enum=list(BUCKETS))
_STAT = _p("string", "Statistic per interval; default depends on the metric (sum for cumulative metrics, otherwise avg)", enum=STATS)

TOOLS: dict[str, Tool] = {t.name: t for t in [
    Tool("list_available_metrics",
         "List the health metrics for which the user has data (id, name, unit, first/last date), plus derived metrics, workout count "
         "and activity ring days. Call this first when unsure which metric ids exist.",
         {"group": _p("string", "Optional filter by group, e.g. heart, body, activity, sleep")}, list_available_metrics),
    Tool("get_latest", "Latest stored value for up to 10 metrics (e.g. body weight, resting heart rate).",
         {"types": _p("strings", "Metric ids from list_available_metrics", required=True)}, get_latest),
    Tool("get_series", f"Time series of one metric, aggregated per interval (max {MAX_POINTS} points, latest first cut). "
                       "Intervals without data are omitted.",
         {"type": _p("string", "Metric id", required=True), **_RANGE, "interval": _INTERVAL, "statistic": _STAT}, get_series),
    Tool("get_stats", "Descriptive statistics (n, min, max, mean, median, stddev) and linear trend of one metric over a period.",
         {"type": _p("string", "Metric id", required=True), **_RANGE, "interval": _INTERVAL, "statistic": _STAT}, get_stats),
    Tool("get_correlation", "Pearson/Spearman correlation between two metrics over overlapping intervals; lag shifts metric B "
                            "by N intervals (e.g. sleep of the night vs. HRV next day). A correlation is not causation.",
         {"type_a": _p("string", "First metric id", required=True), "type_b": _p("string", "Second metric id", required=True),
          **_RANGE, "interval": _INTERVAL, "lag": _p("integer", "Shift of B in intervals (0-14)", minimum=0, maximum=14)}, get_correlation),
    Tool("compare_periods", "Compare one metric between two periods A and B (mean per day with data, total, change).",
         {"type": _p("string", "Metric id", required=True), "a_from": _p("date", "Period A start", required=True),
          "a_to": _p("date", "Period A end", required=True), "b_from": _p("date", "Period B start", required=True),
          "b_to": _p("date", "Period B end", required=True), "statistic": _STAT}, compare_periods),
    Tool("get_workouts_summary", "Totals of workouts (count, duration, distance, energy, ascent) per activity, optionally grouped "
                                 "per week/month/year. Answers e.g. 'how many km cycling this year?'.",
         {**_RANGE, "activity": _p("string", "Activity name in English lower case, e.g. running, cycling, walking, swimming, hiking"),
          "group": _p("string", "Grouping (default none = whole period)", enum=["none", "week", "month", "year"])}, get_workouts_summary),
    Tool("list_workouts", f"List individual workouts, newest first (max {MAX_WORKOUTS}).",
         {**_RANGE, "activity": _p("string", "Activity name, e.g. running, cycling"),
          "min_distance_km": _p("number", "Minimum distance in km"),
          "limit": _p("integer", f"Number of workouts (1-{MAX_WORKOUTS}, default 20)", minimum=1, maximum=MAX_WORKOUTS)}, list_workouts),
    Tool("get_sleep_summary", "Sleep summary for a period: averages (asleep, deep, REM, core, efficiency), regularity and the latest nights.",
         dict(_RANGE), get_sleep_summary),
    Tool("get_activity_rings", "Activity rings (move, exercise, stand) per day with goals and how many days were closed.",
         dict(_RANGE), get_activity_rings),
    Tool("get_daily_form", "Daily form score 0-100 (50 = as usual) for one day, built from resting heart rate, HRV, sleep and steps "
                           "compared with the user's own 28-day average, with the previous day and notable 7-vs-90-day trends. "
                           "Statistical orientation only, not a medical assessment.",
         {"date": _p("date", "Day to assess (default: today)")}, get_daily_form),
    Tool("get_health_checkup", "Cross-area health check-up: all notable findings across heart, recovery, respiratory, sleep, "
                               "activity, training, body, mobility and hearing, each with severity, evidence numbers and "
                               "suggested help, plus a status per area. Call this FIRST for 'how am I doing', 'is anything "
                               "off', 'what should I look at' and for proactive advice. Statistical orientation only.",
         {}, get_health_checkup),
    Tool("get_training_load", "Training load: workouts per week (count, minutes, distance, energy, load estimate), acute vs. chronic "
                              "load ratio with status and rest days in the last 7 days. Statistical orientation only.",
         {"weeks": _p("integer", "Number of weeks to show (1-12, default 8)", minimum=1, maximum=12)}, get_training_load),
    Tool("get_weekly_summary", "Weekly summary (Monday to Sunday): steps, sleep, resting heart rate, workouts, with the previous week "
                               "for comparison. Statistical orientation only.",
         {"week_start": _p("date", "Monday of the week (default: the last complete week)")}, get_weekly_summary),
]}


def tool_specs() -> list[dict]:
    return [dict(name=t.name, description=t.description, parameters=_json_schema(t.params)) for t in TOOLS.values()]


@dataclass
class ToolOutcome:
    content: str
    ok: bool
    code: str | None = None


def _dump(obj: Any) -> str:
    return json.dumps(obj, ensure_ascii=False, default=str, separators=(",", ":"))


def _safe_args(args: Any) -> dict:
    if not isinstance(args, dict):
        return {}
    return {str(k)[:40]: (v if isinstance(v, (int, float, bool)) or v is None else str(v)[:80] if not isinstance(v, list)
                          else [str(x)[:60] for x in v[:10]]) for k, v in list(args.items())[:12]}


async def run_tool(ctx: ToolContext, name: str, arguments: Any) -> ToolOutcome:
    """Führt ein Werkzeug aus. Wirft nie; Fehler sind ein Werkzeugergebnis. Ergänzt `ctx.trace` (ohne Gesundheitswerte)."""
    entry = dict(name=str(name)[:60], arguments=_safe_args(arguments), ok=False)
    try:
        tool = TOOLS.get(name)
        if tool is None:
            raise ToolError("unknown_tool", f"Unknown tool. Available: {', '.join(TOOLS)}.")
        content = _dump(await tool.handler(ctx, validate_args(tool.params, arguments)))
        if len(content) > MAX_RESULT_CHARS:
            raise ToolError("too_large", "The result is too large. Use a shorter period or a coarser interval.")
        entry["ok"] = True
        ctx.trace.append(entry)
        return ToolOutcome(content, True)
    except ToolError as e:
        code, msg = e.code, e.message
    except HTTPException as e:
        code, msg = "error", str(e.detail)
    except Exception as e:  # noqa: BLE001 - Werkzeugfehler dürfen die Konversation nie abbrechen
        log.warning("tool failed name=%s error=%s", entry["name"], type(e).__name__)
        try:
            await ctx.db.rollback()
        except Exception:  # noqa: BLE001
            pass
        code, msg = "internal_error", "The tool failed. Try different arguments or tell the user the data is unavailable."
    entry["code"] = code
    ctx.trace.append(entry)
    return ToolOutcome(_dump({"error": code, "message": msg}), False, code)


def catalog_groups() -> list[str]:
    return sorted({t["group"] for t in load_catalog()["types"]})
