from collections import defaultdict
from datetime import UTC, date, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..aggregate import rebuild_user
from ..catalog import types_by_id
from ..db import get_session
from ..deps import current_user
from ..models import DailyAggregate, HealthSample, User
from ..schemas import LatestOut, RawSample, SeriesOut, SeriesPoint, TypeSummary

router = APIRouter(prefix="/data", tags=["data"])
BUCKETS = ("day", "week", "month", "year")


def _bucket_start(d: date, bucket: str) -> date:
    if bucket == "week":
        return d - timedelta(days=d.weekday())  # Montag
    if bucket == "month":
        return d.replace(day=1)
    if bucket == "year":
        return d.replace(month=1, day=1)
    return d


def _spec(type_: str) -> dict:
    spec = types_by_id().get(type_)
    if spec is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Unbekannter Datentyp.")
    return spec


@router.get("/types", response_model=list[TypeSummary])
async def types_with_data(user: User = Depends(current_user), db: AsyncSession = Depends(get_session)):
    rows = await db.execute(
        select(HealthSample.type, func.count(), func.min(HealthSample.start_at), func.max(HealthSample.end_at))
        .where(HealthSample.user_id == user.id).group_by(HealthSample.type).order_by(HealthSample.type)
    )
    return [TypeSummary(type=t, count=c, first_at=a, last_at=b) for t, c, a, b in rows]


@router.get("/series", response_model=SeriesOut)
async def series(
    type: str = Query(), start: date | None = Query(default=None, alias="from"), end: date | None = Query(default=None, alias="to"),
    bucket: str = Query(default="day"), user: User = Depends(current_user), db: AsyncSession = Depends(get_session),
) -> SeriesOut:
    """Zeitreihe aus den Tagesaggregaten. Tage ohne Daten fehlen in der Antwort (keine Nullwerte)."""
    if bucket not in BUCKETS:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Ungültiges Intervall.")
    spec = _spec(type)
    q = select(DailyAggregate).where(DailyAggregate.user_id == user.id, DailyAggregate.type == type)
    if start:
        q = q.where(DailyAggregate.day >= start)
    if end:
        q = q.where(DailyAggregate.day <= end)
    rows = (await db.scalars(q.order_by(DailyAggregate.day))).all()
    groups: dict[date, list[DailyAggregate]] = defaultdict(list)
    for r in rows:
        groups[_bucket_start(r.day, bucket)].append(r)
    points = []
    for b in sorted(groups):
        g = groups[b]
        vals = [r for r in g if r.sum is not None]
        n_values = sum(r.count for r in vals)
        total = sum(r.sum for r in vals) if vals else None
        avg = None
        if vals and n_values:
            avg = sum(r.avg * r.count for r in vals if r.avg is not None) / n_values
        dur = [r.duration_s for r in g if r.duration_s is not None]
        points.append(SeriesPoint(
            bucket=b, count=sum(r.count for r in g), days=len(g), sum=total,
            min=min((r.min for r in vals if r.min is not None), default=None),
            max=max((r.max for r in vals if r.max is not None), default=None),
            avg=avg, duration_s=sum(dur) if dur else None,
        ))
    return SeriesOut(type=type, unit=spec.get("unit"), aggregation=spec["aggregation"], bucket=bucket, points=points)


@router.get("/latest", response_model=list[LatestOut])
async def latest(
    types: str = Query(description="Kommagetrennte Datentypen"),
    user: User = Depends(current_user), db: AsyncSession = Depends(get_session),
):
    out = []
    for t in [x for x in types.split(",") if x][:40]:
        _spec(t)
        row = await db.scalar(
            select(HealthSample).where(HealthSample.user_id == user.id, HealthSample.type == t)
            .order_by(HealthSample.end_at.desc()).limit(1)
        )
        if row:
            out.append(LatestOut(type=t, value=row.value, unit=row.unit, category_value=row.category_value,
                                 at=row.end_at, source_name=row.source_name))
    return out


@router.get("/samples", response_model=list[RawSample])
async def samples(
    type: str = Query(), start: datetime = Query(alias="from"), end: datetime = Query(alias="to"),
    limit: int = Query(default=5000, le=20000), user: User = Depends(current_user),
    db: AsyncSession = Depends(get_session),
):
    _spec(type)

    def utc(dt: datetime) -> datetime:
        return dt.astimezone(UTC) if dt.tzinfo else dt.replace(tzinfo=UTC)

    rows = await db.scalars(
        select(HealthSample).where(
            HealthSample.user_id == user.id, HealthSample.type == type,
            HealthSample.start_at >= utc(start), HealthSample.start_at < utc(end),
        ).order_by(HealthSample.start_at).limit(limit)
    )
    return [RawSample(start=r.start_at, end=r.end_at, value=r.value, category_value=r.category_value,
                      source_name=r.source_name) for r in rows]


@router.post("/rebuild")
async def rebuild(user: User = Depends(current_user), db: AsyncSession = Depends(get_session)) -> dict[str, int]:
    """Berechnet die eigenen Tagesaggregate aus den Rohdaten neu."""
    n = await rebuild_user(db, user)
    await db.commit()
    return {"days": n}
