from collections import defaultdict
from datetime import UTC, date, datetime, time, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
import uuid

from ..aggregate import user_tz
from ..db import get_session
from ..deps import current_user
from ..sharing import GPS, WORKOUT, Scope, data_scope
from ..origin import merge_workouts, union
from ..geo import Pt, process_route
from ..models import HealthSample, RoutePoint, User, UserPreference, Workout, WorkoutRoute, WorkoutStatistic, as_utc
from ..schemas import PreferencesIn, WorkoutDetail, WorkoutStatOut, WorkoutSummary, ZoneOut

router = APIRouter(tags=["workouts"])
HR = "HKQuantityTypeIdentifierHeartRate"
ZONE_BOUNDS = [(0.50, 0.60), (0.60, 0.70), (0.70, 0.80), (0.80, 0.90), (0.90, 1.01)]


async def _max_hr(db: AsyncSession, user: User) -> int:
    pref = await db.get(UserPreference, user.id)
    return int((pref.data or {}).get("max_hr", 190)) if pref else 190


async def _workout(db: AsyncSession, user: User, wid: uuid.UUID) -> Workout:
    w = await db.get(Workout, wid)
    if w is None or w.user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Workout nicht gefunden.")
    return w


async def _hr_samples(db: AsyncSession, user: User, w: Workout) -> list[tuple[datetime, float]]:
    rows = await db.execute(
        select(HealthSample.start_at, HealthSample.value).where(
            HealthSample.user_id == user.id, HealthSample.type == HR, HealthSample.value.is_not(None),
            HealthSample.start_at >= w.start_at, HealthSample.start_at <= w.end_at,
        ).order_by(HealthSample.start_at)
    )
    return [(as_utc(a), v) for a, v in rows]


def zones_for(hr: list[tuple[datetime, float]], max_hr: int, end: datetime) -> list[ZoneOut]:
    """Zeit je Pulszone. Jeder Messwert gilt bis zum nächsten (höchstens 60 s)."""
    secs = [0.0] * len(ZONE_BOUNDS)
    for i, (t, v) in enumerate(hr):
        nxt = hr[i + 1][0] if i + 1 < len(hr) else min(as_utc(end), t + timedelta(seconds=60))
        d = min(max((nxt - t).total_seconds(), 0.0), 60.0)
        for z, (lo, hi) in enumerate(ZONE_BOUNDS):
            if lo * max_hr <= v < hi * max_hr:
                secs[z] += d
                break
    return [ZoneOut(zone=z + 1, label=f"Z{z + 1}", from_bpm=round(lo * max_hr), to_bpm=None if hi > 1 else round(hi * max_hr), seconds=secs[z])
            for z, (lo, hi) in enumerate(ZONE_BOUNDS)]


@router.get("/workouts", response_model=list[WorkoutSummary])
async def list_workouts(
    start: date | None = Query(default=None, alias="from"), end: date | None = Query(default=None, alias="to"),
    activity: str | None = None, min_distance_km: float | None = Query(default=None, ge=0),
    limit: int = Query(default=100, le=500), offset: int = Query(default=0, ge=0),
    scope: Scope = Depends(data_scope), db: AsyncSession = Depends(get_session),
):
    scope.require(WORKOUT)
    user = scope.user
    tz = user_tz(user)
    q = select(Workout).where(Workout.user_id == user.id)
    if start:
        q = q.where(Workout.start_at >= datetime.combine(start, time.min, tzinfo=tz).astimezone(UTC))
    if end:
        q = q.where(Workout.start_at < datetime.combine(end + timedelta(days=1), time.min, tzinfo=tz).astimezone(UTC))
    if activity:
        q = q.where(Workout.activity_name == activity)
    if min_distance_km is not None:
        q = q.where(Workout.distance_m >= min_distance_km * 1000)
    rows = merge_workouts(await db.scalars(q.order_by(Workout.start_at.desc())))
    return rows[offset:offset + limit]


@router.get("/workouts/summary")
async def workouts_summary(
    start: date | None = Query(default=None, alias="from"), end: date | None = Query(default=None, alias="to"),
    group: str = Query(default="month", pattern="^(week|month|year|none)$"),
    scope: Scope = Depends(data_scope), db: AsyncSession = Depends(get_session),
):
    """Summen je Sportart (und Zeitraum): z. B. «Wie viele Kilometer bin ich dieses Jahr Rad gefahren?»"""
    scope.require(WORKOUT)
    user = scope.user
    tz = user_tz(user)
    q = select(Workout).where(Workout.user_id == user.id)
    if start:
        q = q.where(Workout.start_at >= datetime.combine(start, time.min, tzinfo=tz).astimezone(UTC))
    if end:
        q = q.where(Workout.start_at < datetime.combine(end + timedelta(days=1), time.min, tzinfo=tz).astimezone(UTC))
    from ..seriesutil import bucket_start
    acc: dict[tuple[str, str], dict] = defaultdict(lambda: dict(count=0, duration_s=0.0, distance_m=0.0, energy_kcal=0.0, ascent_m=0.0))
    for w in merge_workouts(await db.scalars(q.order_by(Workout.start_at))):
        d = as_utc(w.start_at).astimezone(tz).date()
        key = "all" if group == "none" else bucket_start(d, group).isoformat()
        a = acc[(key, w.activity_name)]
        a["count"] += 1
        a["duration_s"] += w.duration_s
        a["distance_m"] += w.distance_m or 0
        a["energy_kcal"] += w.energy_kcal or 0
        a["ascent_m"] += w.elevation_gain_m or 0
    rows = [dict(period=k[0], activity=k[1], **v) for k, v in sorted(acc.items())]
    totals: dict[str, dict] = defaultdict(lambda: dict(count=0, duration_s=0.0, distance_m=0.0, energy_kcal=0.0, ascent_m=0.0))
    for r in rows:
        for f in ("count", "duration_s", "distance_m", "energy_kcal", "ascent_m"):
            totals[r["activity"]][f] += r[f]
    return dict(group=group, rows=rows, totals=[dict(activity=k, **v) for k, v in sorted(totals.items())])


@router.get("/workouts/compare")
async def compare(ids: str = Query(description="2 bis 5 Workout-IDs, kommagetrennt"),
                  scope: Scope = Depends(data_scope), db: AsyncSession = Depends(get_session)):
    scope.require(WORKOUT)
    user = scope.user
    try:
        wanted = [uuid.UUID(x) for x in ids.split(",") if x]
    except ValueError:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Ungültige Workout-ID.") from None
    if not 2 <= len(wanted) <= 5:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Bitte 2 bis 5 Workouts auswählen.")
    max_hr = await _max_hr(db, user)
    out = []
    for wid in wanted:
        w = await _workout(db, user, wid)
        hr = await _hr_samples(db, user, w)
        splits = []
        if w.has_route:
            if scope.allows(GPS):  # Splits stammen aus der Route
                route = await _route(db, user, w, hr)
                splits = route["splits"]
        out.append(dict(workout=WorkoutSummary.model_validate(w), zones=zones_for(hr, max_hr, w.end_at), splits=splits,
                        pace_s_per_km=(w.duration_s / (w.distance_m / 1000)) if w.distance_m else None,
                        avg_speed_kmh=(w.distance_m / w.duration_s * 3.6) if w.distance_m and w.duration_s else None))
    return dict(max_hr=max_hr, items=out)


@router.get("/workouts/{workout_id}", response_model=WorkoutDetail)
async def workout_detail(workout_id: uuid.UUID, scope: Scope = Depends(data_scope), db: AsyncSession = Depends(get_session)):
    scope.require(WORKOUT)
    user = scope.user
    w = await _workout(db, user, workout_id)
    stats = list(await db.scalars(select(WorkoutStatistic).where(WorkoutStatistic.workout_id == w.id)))
    max_hr = await _max_hr(db, user)
    hr = await _hr_samples(db, user, w)
    base = WorkoutSummary.model_validate(w).model_dump()
    # Herkunft auch hier: dasselbe Training kann zusätzlich von der anderen Plattform vorliegen.
    near = await db.scalars(select(Workout).where(
        Workout.user_id == user.id, Workout.start_at >= w.start_at - timedelta(days=1), Workout.start_at <= w.end_at))
    for group in [merge_workouts([w, other]) for other in near if other.id != w.id and other.origin != w.origin]:
        if len(group) == 1:
            base["origins"] = union([*base["origins"], *group[0].origins])
    return WorkoutDetail(**base, statistics=[WorkoutStatOut.model_validate(s) for s in stats],
                         zones=zones_for(hr, max_hr, w.end_at), max_hr_setting=max_hr)


async def _route(db: AsyncSession, user: User, w: Workout, hr: list[tuple[datetime, float]], max_points: int = 1500) -> dict:
    route = await db.scalar(select(WorkoutRoute).where(WorkoutRoute.workout_id == w.id, WorkoutRoute.user_id == user.id))
    if route is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Keine Route vorhanden.")
    rows = await db.scalars(select(RoutePoint).where(RoutePoint.route_id == route.id).order_by(RoutePoint.seq))
    pts = [Pt(t=r.t, lat=r.lat, lon=r.lon, alt=r.alt, speed=r.speed) for r in rows]
    return process_route(pts, max_points=max_points, hr=hr)


@router.get("/workouts/{workout_id}/route")
async def workout_route(workout_id: uuid.UUID, max_points: int = Query(default=1500, ge=50, le=5000),
                        scope: Scope = Depends(data_scope), db: AsyncSession = Depends(get_session)):
    """Route mit Höhenprofil, Geschwindigkeits- und Pulsverlauf (Puls nur wenn zeitlich zuordenbar), Splits pro km."""
    scope.require(WORKOUT)
    scope.require(GPS)  # GPS-Routen sind eine eigene Freigabekategorie
    user = scope.user
    w = await _workout(db, user, workout_id)
    hr = await _hr_samples(db, user, w)
    r = await _route(db, user, w, hr, max_points)
    r["start"] = r["coordinates"][0] if r["coordinates"] else None
    r["end"] = r["coordinates"][-1] if r["coordinates"] else None
    return r


@router.get("/me/preferences")
async def get_preferences(user: User = Depends(current_user), db: AsyncSession = Depends(get_session)):
    pref = await db.get(UserPreference, user.id)
    return dict(max_hr=(pref.data or {}).get("max_hr") if pref else None, max_hr_default=190)


@router.put("/me/preferences")
async def set_preferences(body: PreferencesIn, user: User = Depends(current_user), db: AsyncSession = Depends(get_session)):
    pref = await db.get(UserPreference, user.id)
    data = dict(pref.data or {}) if pref else {}
    if body.max_hr is None:
        data.pop("max_hr", None)
    else:
        data["max_hr"] = body.max_hr
    if pref is None:
        db.add(UserPreference(user_id=user.id, data=data))
    else:
        pref.data = data
    await db.commit()
    return dict(max_hr=data.get("max_hr"), max_hr_default=190)


