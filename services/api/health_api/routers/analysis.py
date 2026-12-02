"""Frei kombinierbare Messreihen, Statistik, Korrelation und Export."""
import csv
import io
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..catalog import types_by_id
from ..db import get_session
from ..deps import current_user
from ..sharing import Scope, data_scope
from ..origin import merge_workouts
from ..models import DailyAggregate, User, Workout, as_utc
from ..aggregate import user_tz
from ..routers.sleep import load_nights
from ..seriesutil import BUCKETS, bucket_rows, bucket_start
from ..stats import correlation_p_value, describe, linear_trend, pearson, spearman

router = APIRouter(prefix="/analysis", tags=["analysis"])

# Abgeleitete Tagesreihen (nicht direkt aus HealthKit-Typen): Schlaf und Workouts.
VIRTUAL: dict[str, dict] = {
    "virtual:sleep_asleep_h": dict(name={"de": "Schlafdauer", "en": "Time asleep"}, unit="h", agg="avg"),
    "virtual:sleep_deep_h": dict(name={"de": "Tiefschlaf", "en": "Deep sleep"}, unit="h", agg="avg"),
    "virtual:sleep_rem_h": dict(name={"de": "REM-Schlaf", "en": "REM sleep"}, unit="h", agg="avg"),
    "virtual:sleep_efficiency": dict(name={"de": "Schlafeffizienz", "en": "Sleep efficiency"}, unit="percent", agg="avg"),
    "virtual:workout_duration_min": dict(name={"de": "Trainingsdauer", "en": "Workout duration"}, unit="min", agg="sum"),
    "virtual:workout_distance_km": dict(name={"de": "Trainingsdistanz", "en": "Workout distance"}, unit="km", agg="sum"),
    "virtual:workout_energy_kcal": dict(name={"de": "Trainingsenergie", "en": "Workout energy"}, unit="kcal", agg="sum"),
    "virtual:workout_count": dict(name={"de": "Anzahl Workouts", "en": "Workout count"}, unit="count", agg="sum"),
}
STATS = ("avg", "sum", "min", "max")


def _stat_for(type_: str, requested: str | None) -> str:
    if requested:
        if requested not in STATS:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Ungültige Statistik.")
        return requested
    agg = VIRTUAL[type_]["agg"] if type_ in VIRTUAL else (types_by_id().get(type_) or {}).get("aggregation")
    return "sum" if agg == "sum" else "avg"


async def _daily_virtual(db: AsyncSession, user: User, type_: str, start: date | None, end: date | None) -> dict[date, float]:
    tz = user_tz(user)
    s = start or date(2000, 1, 1)
    e = end or date(2100, 1, 1)
    out: dict[date, float] = {}
    if type_.startswith("virtual:sleep"):
        for n in await load_nights(db, user, s if start else date(2010, 1, 1), e if end else date.today()):
            if type_ == "virtual:sleep_asleep_h" and n["asleep_s"] > 0:
                out[n["date"]] = n["asleep_s"] / 3600
            elif type_ == "virtual:sleep_deep_h" and n["deep_s"] > 0:
                out[n["date"]] = n["deep_s"] / 3600
            elif type_ == "virtual:sleep_rem_h" and n["rem_s"] > 0:
                out[n["date"]] = n["rem_s"] / 3600
            elif type_ == "virtual:sleep_efficiency" and n["efficiency"]:
                out[n["date"]] = n["efficiency"]
        return out
    for w in merge_workouts(await db.scalars(select(Workout).where(Workout.user_id == user.id).order_by(Workout.start_at))):
        d = as_utc(w.start_at).astimezone(tz).date()
        if (start and d < start) or (end and d > end):
            continue
        v = {"virtual:workout_duration_min": w.duration_s / 60, "virtual:workout_distance_km": (w.distance_m or 0) / 1000,
             "virtual:workout_energy_kcal": w.energy_kcal or 0, "virtual:workout_count": 1}[type_]
        out[d] = out.get(d, 0) + v
    return out


async def load_series(db: AsyncSession, user: User, type_: str, start: date | None, end: date | None, bucket: str, stat: str) -> dict[date, float]:
    """Wert je Intervall-Start. Intervalle ohne Daten fehlen (werden NICHT als 0 gewertet)."""
    if bucket not in BUCKETS:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Ungültiges Intervall.")
    if type_ in VIRTUAL:
        daily = await _daily_virtual(db, user, type_, start, end)
        groups: dict[date, list[float]] = {}
        for d, v in daily.items():
            groups.setdefault(bucket_start(d, bucket), []).append(v)
        fn = {"sum": sum, "avg": lambda x: sum(x) / len(x), "min": min, "max": max}[stat]
        return {b: fn(v) for b, v in groups.items()}
    if type_ not in types_by_id():
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"Unbekannter Datentyp: {type_}")
    q = select(DailyAggregate).where(DailyAggregate.user_id == user.id, DailyAggregate.type == type_)
    if start:
        q = q.where(DailyAggregate.day >= start)
    if end:
        q = q.where(DailyAggregate.day <= end)
    pts = bucket_rows(list((await db.scalars(q.order_by(DailyAggregate.day))).all()), bucket)
    pick = {"sum": lambda p: p.sum, "avg": lambda p: p.avg, "min": lambda p: p.min, "max": lambda p: p.max}[stat]
    return {p.bucket: pick(p) for p in pts if pick(p) is not None}


@router.get("/catalog")
async def virtual_catalog(_: User = Depends(current_user)):
    return [dict(id=k, **v) for k, v in VIRTUAL.items()]


@router.get("/series")
async def series(
    types: str = Query(description="Bis zu 8 Reihen, kommagetrennt (HealthKit-Typen oder virtual:*)"),
    stats: str | None = Query(default=None, description="Optional je Reihe: avg|sum|min|max, kommagetrennt"),
    start: date | None = Query(default=None, alias="from"), end: date | None = Query(default=None, alias="to"),
    bucket: str = "day", scope: Scope = Depends(data_scope), db: AsyncSession = Depends(get_session),
):
    user = scope.user
    ids = [t for t in types.split(",") if t][:8]
    for t in ids:
        scope.require_type(t)
    if not ids:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Keine Messreihe gewählt.")
    wanted = (stats or "").split(",") if stats else []
    data, meta = [], []
    for i, t in enumerate(ids):
        st = _stat_for(t, wanted[i] if i < len(wanted) and wanted[i] else None)
        data.append(await load_series(db, user, t, start, end, bucket, st))
        spec = VIRTUAL.get(t) or types_by_id().get(t, {})
        meta.append(dict(type=t, stat=st, unit=spec.get("unit")))
    buckets = sorted({b for d in data for b in d})
    return dict(bucket=bucket, buckets=buckets,
                series=[dict(**m, values=[d.get(b) for b in buckets]) for m, d in zip(meta, data, strict=True)])


@router.get("/stats")
async def stats(type: str, stat: str | None = None, start: date | None = Query(default=None, alias="from"),
                end: date | None = Query(default=None, alias="to"), bucket: str = "day",
                scope: Scope = Depends(data_scope), db: AsyncSession = Depends(get_session)):
    scope.require_type(type)
    user = scope.user
    st = _stat_for(type, stat)
    d = await load_series(db, user, type, start, end, bucket, st)
    keys = sorted(d)
    desc = describe([d[k] for k in keys])
    # Trend über den vollständigen Raster (fehlende Intervalle bleiben leer)
    trend = linear_trend([d.get(k) for k in keys])
    half = len(keys) // 2
    first, second = [d[k] for k in keys[:half]], [d[k] for k in keys[half:]]
    change = None
    if first and second and sum(first) / len(first) != 0:
        change = (sum(second) / len(second) - sum(first) / len(first)) / abs(sum(first) / len(first))
    return dict(type=type, stat=st, bucket=bucket, intervals_with_data=len(keys), first=keys[0] if keys else None,
                last=keys[-1] if keys else None, **desc, trend_slope_per_interval=trend["slope"], trend_total_change=trend["change"],
                trend_r2=trend["r2"], half_change_ratio=change)


@router.get("/correlation")
async def correlation(a: str, b: str, start: date | None = Query(default=None, alias="from"),
                      end: date | None = Query(default=None, alias="to"), bucket: str = "day", lag: int = Query(default=0, ge=0, le=14),
                      scope: Scope = Depends(data_scope), db: AsyncSession = Depends(get_session)):
    """Zusammenhang zweier Reihen über gemeinsame Intervalle. `lag` verschiebt B um n Intervalle nach hinten
    (z. B. Schlaf der Nacht vs. HRV am Folgetag). Eine Korrelation beweist KEINE Ursache."""
    scope.require_type(a)
    scope.require_type(b)
    user = scope.user
    da = await load_series(db, user, a, start, end, bucket, _stat_for(a, None))
    db_ = await load_series(db, user, b, start, end, bucket, _stat_for(b, None))
    from datetime import timedelta
    step = {"day": 1, "week": 7, "month": 30, "year": 365}[bucket] * lag
    pairs = [(da[k], db_[k2]) for k in sorted(da) if (k2 := k + timedelta(days=step)) in db_]
    n = len(pairs)
    if n < 5:
        return dict(a=a, b=b, n=n, bucket=bucket, lag=lag, pearson=None, spearman=None, p_value=None, enough_data=False,
                    note="causation_warning")
    x, y = [p[0] for p in pairs], [p[1] for p in pairs]
    r = pearson(x, y)
    return dict(a=a, b=b, n=n, bucket=bucket, lag=lag, enough_data=True, pearson=r, spearman=spearman(x, y),
                p_value=correlation_p_value(r, n) if r is not None else None, note="causation_warning",
                points=[dict(x=p[0], y=p[1]) for p in pairs[:2000]])


@router.get("/export")
async def export(types: str, format: str = Query(default="csv", pattern="^(csv|json)$"),
                 start: date | None = Query(default=None, alias="from"), end: date | None = Query(default=None, alias="to"),
                 bucket: str = "day", date_format: str = Query(default="ch", pattern="^(ch|iso)$"),
                 scope: Scope = Depends(data_scope), db: AsyncSession = Depends(get_session)):
    """Export der gewählten Reihen. CSV: Semikolon, UTF-8 mit BOM (Excel), Datum dd.MM.yyyy (ch) oder ISO."""
    result = await series(types=types, stats=None, start=start, end=end, bucket=bucket, scope=scope, db=db)
    def fmt(d: date) -> str:
        return d.strftime("%d.%m.%Y") if date_format == "ch" else d.isoformat()

    if format == "json":
        payload = dict(bucket=bucket, series=[dict(type=s["type"], unit=s["unit"], stat=s["stat"],
                       points=[dict(date=fmt(b), value=v) for b, v in zip(result["buckets"], s["values"], strict=True) if v is not None])
                       for s in result["series"]])
        import json
        return Response(json.dumps(payload, ensure_ascii=False), media_type="application/json",
                        headers={"Content-Disposition": 'attachment; filename="health-export.json"'})
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=";")
    w.writerow(["Datum"] + [f'{s["type"]} ({s["stat"]}, {s["unit"] or ""})' for s in result["series"]])
    for i, b in enumerate(result["buckets"]):
        w.writerow([fmt(b)] + ["" if s["values"][i] is None else repr(round(s["values"][i], 6)) for s in result["series"]])
    return Response("﻿" + buf.getvalue(), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": 'attachment; filename="health-export.csv"'})
