from datetime import UTC, date, datetime

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..aggregate import rebuild_user
from ..catalog import types_by_id
from ..db import get_session
from ..deps import current_user
from ..sharing import Scope, category_of_type, data_scope
from ..models import DailyAggregate, HealthSample, User, Workout
from ..origin import union
from ..schemas import LatestOut, RawSample, SeriesOut, TypeSummary
from ..seriesutil import BUCKETS, bucket_rows

router = APIRouter(prefix="/data", tags=["data"])
def _spec(type_: str) -> dict:
    spec = types_by_id().get(type_)
    if spec is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Unbekannter Datentyp.")
    return spec


@router.get("/platforms", response_model=list[str])
async def platforms(scope: Scope = Depends(data_scope), db: AsyncSession = Depends(get_session)) -> list[str]:
    """Plattformen mit gespeicherten Daten, unabhängig vom Schalter (nur für freigegebene Kategorien)."""
    found = await db.execute(select(HealthSample.type, HealthSample.origin).where(HealthSample.user_id == scope.user.id).distinct())
    values = [o for t, o in found if scope.allows(category_of_type(t))]
    if scope.allows("workout"):
        values += list(await db.scalars(select(Workout.origin).where(Workout.user_id == scope.user.id).distinct()))
    return union(values)


@router.get("/types", response_model=list[TypeSummary])
async def types_with_data(scope: Scope = Depends(data_scope), db: AsyncSession = Depends(get_session)):
    user = scope.user
    rows = await db.execute(
        select(HealthSample.type, func.count(), func.min(HealthSample.start_at), func.max(HealthSample.end_at))
        .where(HealthSample.user_id == user.id).group_by(HealthSample.type).order_by(HealthSample.type)
    )
    found = await db.execute(select(HealthSample.type, HealthSample.origin).where(HealthSample.user_id == user.id).distinct())
    origins: dict[str, list[str]] = {}
    for t, o in found:
        origins.setdefault(t, []).append(o)
    return [TypeSummary(type=t, count=c, first_at=a, last_at=b, origins=union(origins.get(t, [])))
            for t, c, a, b in rows if scope.allows(category_of_type(t))]


@router.get("/series", response_model=SeriesOut)
async def series(
    type: str = Query(), start: date | None = Query(default=None, alias="from"), end: date | None = Query(default=None, alias="to"),
    bucket: str = Query(default="day"), scope: Scope = Depends(data_scope), db: AsyncSession = Depends(get_session),
) -> SeriesOut:
    """Zeitreihe aus den Tagesaggregaten. Tage ohne Daten fehlen in der Antwort (keine Nullwerte)."""
    if bucket not in BUCKETS:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Ungültiges Intervall.")
    spec = _spec(type)
    scope.require_type(type)
    user = scope.user
    q = select(DailyAggregate).where(DailyAggregate.user_id == user.id, DailyAggregate.type == type)
    if start:
        q = q.where(DailyAggregate.day >= start)
    if end:
        q = q.where(DailyAggregate.day <= end)
    rows = list((await db.scalars(q.order_by(DailyAggregate.day))).all())
    points = bucket_rows(rows, bucket)
    return SeriesOut(type=type, unit=spec.get("unit"), aggregation=spec["aggregation"], bucket=bucket, points=points,
                     origins=union(r.origins for r in rows))


MAX_SPARKLINES = 60


@router.get("/sparklines", response_model=list[SeriesOut])
async def sparklines(
    types: str = Query(max_length=8000, description=f"Kommagetrennte Datentypen (höchstens {MAX_SPARKLINES})"),
    start: date | None = Query(default=None, alias="from"), end: date | None = Query(default=None, alias="to"),
    bucket: str = Query(default="day"), scope: Scope = Depends(data_scope), db: AsyncSession = Depends(get_session),
) -> list[SeriesOut]:
    """Sammelabruf für Verläufe (Mini-Diagramme): je Datentyp ein Eintrag in der Form von /series, in der angefragten Reihenfolge.

    Mit nur einer Abfrage auf die Tagesaggregate. Unbekannte Typen und Typen, die der Freigabebereich nicht erlaubt, werden still
    ausgelassen (kein 403/404, damit die Familienansicht nicht bricht). Typen ohne Daten erscheinen mit leerer Punkteliste."""
    if bucket not in BUCKETS:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Ungültiges Intervall.")
    wanted = list(dict.fromkeys(t for t in (x.strip() for x in types.split(",")) if t))  # ohne Leerwerte und Doppelte
    if len(wanted) > MAX_SPARKLINES:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, f"Höchstens {MAX_SPARKLINES} Datentypen je Abruf.")
    catalog = types_by_id()
    allowed = [t for t in wanted if t in catalog and scope.allows(category_of_type(t))]
    by_type: dict[str, list[DailyAggregate]] = {t: [] for t in allowed}
    if allowed:
        q = select(DailyAggregate).where(DailyAggregate.user_id == scope.user.id, DailyAggregate.type.in_(allowed))
        if start:
            q = q.where(DailyAggregate.day >= start)
        if end:
            q = q.where(DailyAggregate.day <= end)
        for row in await db.scalars(q.order_by(DailyAggregate.type, DailyAggregate.day)):
            by_type[row.type].append(row)
    return [SeriesOut(type=t, unit=catalog[t].get("unit"), aggregation=catalog[t]["aggregation"], bucket=bucket,
                      points=bucket_rows(by_type[t], bucket),
                      origins=union(r.origins for r in by_type[t])) for t in allowed]


@router.get("/latest", response_model=list[LatestOut])
async def latest(
    types: str = Query(description="Kommagetrennte Datentypen"),
    scope: Scope = Depends(data_scope), db: AsyncSession = Depends(get_session),
):
    user = scope.user
    out = []
    for t in [x for x in types.split(",") if x][:40]:
        _spec(t)
        scope.require_type(t)
        row = await db.scalar(
            select(HealthSample).where(HealthSample.user_id == user.id, HealthSample.type == t)
            .order_by(HealthSample.end_at.desc()).limit(1)
        )
        if row:
            out.append(LatestOut(type=t, value=row.value, unit=row.unit, category_value=row.category_value,
                                 at=row.end_at, source_name=row.source_name, origin=row.origin))
    return out


@router.get("/samples", response_model=list[RawSample])
async def samples(
    type: str = Query(), start: datetime = Query(alias="from"), end: datetime = Query(alias="to"),
    limit: int = Query(default=5000, le=20000), scope: Scope = Depends(data_scope),
    db: AsyncSession = Depends(get_session),
):
    _spec(type)
    scope.require_type(type)
    user = scope.user

    def utc(dt: datetime) -> datetime:
        return dt.astimezone(UTC) if dt.tzinfo else dt.replace(tzinfo=UTC)

    rows = await db.scalars(
        select(HealthSample).where(
            HealthSample.user_id == user.id, HealthSample.type == type,
            HealthSample.start_at >= utc(start), HealthSample.start_at < utc(end),
        ).order_by(HealthSample.start_at).limit(limit)
    )
    return [RawSample(start=r.start_at, end=r.end_at, value=r.value, category_value=r.category_value,
                      source_name=r.source_name, origin=r.origin) for r in rows]


@router.post("/rebuild")
async def rebuild(user: User = Depends(current_user), db: AsyncSession = Depends(get_session)) -> dict[str, int]:
    """Berechnet die eigenen Tagesaggregate aus den Rohdaten neu."""
    n = await rebuild_user(db, user)
    await db.commit()
    return {"days": n}
