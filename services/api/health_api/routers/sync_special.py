"""Spezialisierte Upload-Adapter: Workouts (mit Statistiken), GPS-Routen, Aktivitätsringe, EKG."""
import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from ..db import get_session
from ..deps import current_user
from ..origin import origin_for
from ..models import (
    ActivitySummary, EcgRecord, RoutePoint, SyncDeletion, User, Workout, WorkoutRoute,
    WorkoutStatistic, as_utc,
)
from ..schemas import ActivityBatchIn, BatchOut, EcgBatchIn, RouteChunkIn, WorkoutBatchIn
from ..syncutil import own_device, previous_batch, record_batch

router = APIRouter(prefix="/sync", tags=["sync"])
WORKOUT, ACTIVITY, ECG = "HKWorkoutType", "HKActivitySummaryType", "HKElectrocardiogramType"


async def _commit(db: AsyncSession) -> None:
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "Konflikt, bitte wiederholen.") from None


@router.post("/workouts", response_model=BatchOut)
async def upload_workouts(body: WorkoutBatchIn, user: User = Depends(current_user), db: AsyncSession = Depends(get_session)):
    device = await own_device(db, user, body.device_id)
    if (prev := await previous_batch(db, user, body.batch_id)):
        return prev
    incoming = {w.hk_uuid: w for w in body.workouts}
    removed = replaced = 0
    if body.deleted_record_ids:
        removed = (await db.execute(delete(Workout).where(
            Workout.user_id == user.id, Workout.source_record_id.in_(body.deleted_record_ids)))).rowcount or 0
    if body.replaced_record_ids:  # geänderte Records: entfernen (samt Route) und neu anlegen
        replaced = (await db.execute(delete(Workout).where(
            Workout.user_id == user.id, Workout.source_record_id.in_(body.replaced_record_ids)))).rowcount or 0
    existing = set()
    if incoming:
        existing = set(await db.scalars(select(Workout.hk_uuid).where(Workout.user_id == user.id, Workout.hk_uuid.in_(list(incoming)))))
        existing |= set(await db.scalars(select(SyncDeletion.hk_uuid).where(SyncDeletion.user_id == user.id, SyncDeletion.hk_uuid.in_(list(incoming)))))
    inserted = 0
    for u, w in incoming.items():
        if u in existing:
            continue
        if as_utc(w.end) < as_utc(w.start):
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Ende liegt vor dem Beginn.")
        row = Workout(
            user_id=user.id, hk_uuid=u, activity_type=w.activity_type, activity_name=w.activity_name,
            start_at=as_utc(w.start), end_at=as_utc(w.end), duration_s=w.duration_s, distance_m=w.distance_m,
            energy_kcal=w.energy_kcal, elevation_gain_m=w.elevation_gain_m, avg_hr=w.avg_hr, max_hr=w.max_hr,
            indoor=w.indoor, source_name=w.source_name, source_device=w.source_device,
            workout_metadata=w.metadata, has_route=False,
            origin=origin_for(device), source_record_id=w.source_record_id,
        )
        db.add(row)
        await db.flush()
        for st in w.statistics:
            db.add(WorkoutStatistic(workout_id=row.id, stat_type=st.type, sum=st.sum, avg=st.avg, min=st.min, max=st.max, unit=st.unit))
        inserted += 1
    deleted = 0
    if body.deleted_uuids:
        res = await db.execute(delete(Workout).where(Workout.user_id == user.id, Workout.hk_uuid.in_(body.deleted_uuids)))
        deleted = res.rowcount or 0
        for u in body.deleted_uuids:
            db.add(SyncDeletion(user_id=user.id, device_id=device.id, hk_uuid=u, data_type=WORKOUT))
    deleted += removed
    await record_batch(db, user, device, batch_id=body.batch_id, data_type=WORKOUT, received=len(body.workouts),
                       inserted=max(inserted - replaced, 0), deleted=deleted, anchor=body.anchor, history_complete=body.history_complete)
    await _commit(db)
    return BatchOut(batch_id=body.batch_id, duplicate=False, received=len(body.workouts), inserted=inserted, deleted=deleted)


@router.post("/workouts/{hk_uuid}/route")
async def upload_route_chunk(hk_uuid: uuid.UUID, body: RouteChunkIn, user: User = Depends(current_user), db: AsyncSession = Depends(get_session)) -> dict[str, int]:
    """Lädt Routenpunkte in Blöcken. Idempotent: Punkte ab `offset` werden ersetzt (Offset 0 = Neubeginn)."""
    await own_device(db, user, body.device_id)
    w = await db.scalar(select(Workout).where(Workout.user_id == user.id, Workout.hk_uuid == hk_uuid))
    if w is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Workout nicht gefunden.")
    route = await db.scalar(select(WorkoutRoute).where(WorkoutRoute.workout_id == w.id))
    if route is None:
        route = WorkoutRoute(workout_id=w.id, user_id=user.id, point_count=0)
        db.add(route)
        await db.flush()
    await db.execute(delete(RoutePoint).where(RoutePoint.route_id == route.id, RoutePoint.seq >= body.offset))
    for i, p in enumerate(body.points):
        db.add(RoutePoint(route_id=route.id, seq=body.offset + i, t=as_utc(p.t), lat=p.lat, lon=p.lon, alt=p.alt,
                          h_acc=p.h_acc, v_acc=p.v_acc, speed=p.speed, course=p.course))
    await db.flush()
    route.point_count = await db.scalar(select(func.count()).select_from(RoutePoint).where(RoutePoint.route_id == route.id)) or 0
    w.has_route = route.point_count > 0
    await _commit(db)
    return {"point_count": route.point_count}


@router.post("/activity-summaries", response_model=BatchOut)
async def upload_activity(body: ActivityBatchIn, user: User = Depends(current_user), db: AsyncSession = Depends(get_session)):
    device = await own_device(db, user, body.device_id)
    if (prev := await previous_batch(db, user, body.batch_id)):
        return prev
    days = {s.day: s for s in body.summaries}
    rows = {r.day: r for r in await db.scalars(select(ActivitySummary).where(ActivitySummary.user_id == user.id, ActivitySummary.day.in_(list(days))))} if days else {}
    changed = 0
    for d, s in days.items():
        data = s.model_dump(exclude={"day"})
        if d in rows:
            for k, v in data.items():
                setattr(rows[d], k, v)
        else:
            db.add(ActivitySummary(user_id=user.id, day=d, **data))
            changed += 1  # nur neue Tage zählen (Aktualisierungen sind keine neuen Messwerte)
    await record_batch(db, user, device, batch_id=body.batch_id, data_type=ACTIVITY, received=len(body.summaries),
                       inserted=changed, deleted=0, anchor=body.anchor, history_complete=body.history_complete)
    await _commit(db)
    return BatchOut(batch_id=body.batch_id, duplicate=False, received=len(body.summaries), inserted=changed, deleted=0)


@router.post("/ecg", response_model=BatchOut)
async def upload_ecg(body: EcgBatchIn, user: User = Depends(current_user), db: AsyncSession = Depends(get_session)):
    device = await own_device(db, user, body.device_id)
    if (prev := await previous_batch(db, user, body.batch_id)):
        return prev
    incoming = {r.hk_uuid: r for r in body.records}
    existing = set(await db.scalars(select(EcgRecord.hk_uuid).where(EcgRecord.user_id == user.id, EcgRecord.hk_uuid.in_(list(incoming))))) if incoming else set()
    inserted = 0
    for u, r in incoming.items():
        if u in existing:
            continue
        db.add(EcgRecord(user_id=user.id, hk_uuid=u, start_at=as_utc(r.start), sampling_frequency=r.sampling_frequency,
                         classification=r.classification, average_hr=r.average_hr, symptoms=r.symptoms, voltages_uv=r.voltages_uv))
        inserted += 1
    deleted = 0
    if body.deleted_uuids:
        res = await db.execute(delete(EcgRecord).where(EcgRecord.user_id == user.id, EcgRecord.hk_uuid.in_(body.deleted_uuids)))
        deleted = res.rowcount or 0
    await record_batch(db, user, device, batch_id=body.batch_id, data_type=ECG, received=len(body.records),
                       inserted=inserted, deleted=deleted, anchor=body.anchor, history_complete=body.history_complete)
    await _commit(db)
    return BatchOut(batch_id=body.batch_id, duplicate=False, received=len(body.records), inserted=inserted, deleted=deleted)
