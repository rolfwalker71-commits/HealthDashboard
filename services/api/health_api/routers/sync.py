import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from ..aggregate import local_day, recompute_days, user_tz
from ..catalog import load_catalog, types_by_id
from ..db import get_session
from ..deps import current_user
from ..origin import origin_for
from ..models import (
    Device, HealthSample, SyncBatch, SyncDeletion, SyncError, SyncState, User, as_utc,
)
from ..schemas import (
    BatchIn, BatchOut, DeviceSyncOut, SyncErrorIn, SyncErrorOut, SyncStateOut, SyncStatusOut,
)

router = APIRouter(prefix="/sync", tags=["sync"])


async def _own_device(db: AsyncSession, user: User, device_id: uuid.UUID) -> Device:
    device = await db.get(Device, device_id)
    if device is None or device.user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Gerät nicht gefunden.")
    if device.revoked_at is not None:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Dieses Gerät wurde widerrufen.")
    return device


@router.get("/catalog")
async def catalog() -> dict:
    """Versionierter HealthKit-Datenkatalog (öffentlich lesbar für angemeldete Clients, keine Nutzerdaten)."""
    return load_catalog()


@router.post("/batches", response_model=BatchOut)
async def upload_batch(
    body: BatchIn, user: User = Depends(current_user), db: AsyncSession = Depends(get_session)
) -> BatchOut:
    device = await _own_device(db, user, body.device_id)
    spec = types_by_id().get(body.data_type)
    if spec is None or spec["sync"] != "sync":
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Datentyp wird nicht unterstützt.")

    previous = await db.get(SyncBatch, body.batch_id)
    if previous is not None:
        if previous.user_id != user.id:
            raise HTTPException(status.HTTP_409_CONFLICT, "Batch-ID bereits vergeben.")
        return BatchOut(batch_id=previous.id, duplicate=True, received=previous.sample_count,
                        inserted=previous.inserted_count, deleted=previous.deleted_count)

    for s in body.samples:
        if as_utc(s.end) < as_utc(s.start):
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Ende liegt vor dem Beginn.")

    tz = user_tz(user)
    affected_days = set()

    async def drop_records(ids: list[str]) -> int:
        """Entfernt alle Samples der genannten Quell-Records dieses Typs und merkt die betroffenen Tage."""
        if not ids:
            return 0
        cond = (HealthSample.user_id == user.id, HealthSample.type == body.data_type,
                HealthSample.source_record_id.in_(ids))
        affected_days.update(local_day(g, tz) for g in await db.scalars(select(HealthSample.start_at).where(*cond)))
        return (await db.execute(delete(HealthSample).where(*cond))).rowcount or 0

    removed = await drop_records(body.deleted_record_ids)
    replaced = await drop_records(body.replaced_record_ids)  # danach unten neu angelegt
    incoming = {s.hk_uuid: s for s in body.samples}  # doppelte UUIDs im selben Batch zusammenfassen
    existing: set[uuid.UUID] = set()
    if incoming:
        existing = set(await db.scalars(
            select(HealthSample.hk_uuid).where(
                HealthSample.user_id == user.id, HealthSample.hk_uuid.in_(list(incoming))
            )
        ))
        existing |= set(await db.scalars(
            select(SyncDeletion.hk_uuid).where(
                SyncDeletion.user_id == user.id, SyncDeletion.hk_uuid.in_(list(incoming))
            )
        ))  # bereits gelöschte Samples nicht wieder anlegen (verspätete Batches)
    new = [s for u, s in incoming.items() if u not in existing]
    for s in new:
        db.add(HealthSample(
            user_id=user.id, hk_uuid=s.hk_uuid, type=body.data_type,
            start_at=as_utc(s.start), end_at=as_utc(s.end), value=s.value, unit=s.unit,
            category_value=s.category_value, source_name=s.source_name, source_bundle=s.source_bundle,
            source_device=s.source_device, sample_metadata=s.metadata, upload_device_id=device.id,
            origin=origin_for(device), source_record_id=s.source_record_id,
        ))

    affected_days.update(local_day(s.start, tz) for s in new)
    deleted = 0
    if body.deleted_uuids:
        gone = await db.scalars(
            select(HealthSample.start_at).where(
                HealthSample.user_id == user.id, HealthSample.type == body.data_type,
                HealthSample.hk_uuid.in_(body.deleted_uuids),
            )
        )
        affected_days |= {local_day(g, tz) for g in gone}
        res = await db.execute(
            delete(HealthSample).where(
                HealthSample.user_id == user.id, HealthSample.hk_uuid.in_(body.deleted_uuids)
            )
        )
        deleted = res.rowcount or 0
        for u in body.deleted_uuids:
            db.add(SyncDeletion(user_id=user.id, device_id=device.id, hk_uuid=u, data_type=body.data_type))

    deleted += removed
    await db.flush()
    await recompute_days(db, user, body.data_type, affected_days)
    now = datetime.now(UTC)
    state = await db.scalar(
        select(SyncState).where(SyncState.device_id == device.id, SyncState.data_type == body.data_type)
    )
    if state is None:
        state = SyncState(user_id=user.id, device_id=device.id, data_type=body.data_type,
                          history_complete=False, sample_count=0, deleted_count=0)
        db.add(state)
    state.sample_count = max((state.sample_count or 0) + len(new) - replaced, 0)
    state.deleted_count = (state.deleted_count or 0) + deleted
    if body.anchor is not None:
        state.anchor = body.anchor
    state.history_complete = state.history_complete or body.history_complete
    state.last_synced_at = now
    device.last_seen_at = now
    db.add(SyncBatch(
        id=body.batch_id, user_id=user.id, device_id=device.id, data_type=body.data_type,
        sample_count=len(body.samples), inserted_count=len(new), deleted_count=deleted,
    ))
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()  # parallel eingetroffener identischer Batch: Client soll wiederholen
        raise HTTPException(status.HTTP_409_CONFLICT, "Konflikt, bitte wiederholen.") from None
    return BatchOut(batch_id=body.batch_id, duplicate=False, received=len(body.samples),
                    inserted=len(new), deleted=deleted)


@router.get("/state", response_model=list[SyncStateOut])
async def device_state(
    device_id: uuid.UUID = Query(), user: User = Depends(current_user),
    db: AsyncSession = Depends(get_session),
):
    """Bestätigte Anker eines Geräts (für Wiederaufnahme nach Neuinstallation/Gerätewechsel)."""
    await _own_device(db, user, device_id)
    rows = await db.scalars(select(SyncState).where(SyncState.device_id == device_id))
    return list(rows)


@router.post("/errors", status_code=status.HTTP_201_CREATED)
async def report_error(
    body: SyncErrorIn, user: User = Depends(current_user), db: AsyncSession = Depends(get_session)
) -> dict[str, str]:
    if body.device_id:
        await _own_device(db, user, body.device_id)
    err = SyncError(user_id=user.id, device_id=body.device_id, data_type=body.data_type, message=body.message)
    db.add(err)
    await db.commit()
    return {"id": str(err.id)}


@router.get("/status", response_model=SyncStatusOut)
async def status_overview(user: User = Depends(current_user), db: AsyncSession = Depends(get_session)):
    total = await db.scalar(select(func.count()).select_from(HealthSample).where(HealthSample.user_id == user.id))
    types_with_data = await db.scalar(
        select(func.count(func.distinct(HealthSample.type))).where(HealthSample.user_id == user.id)
    )
    states = list(await db.scalars(select(SyncState).where(SyncState.user_id == user.id)))
    devices = []
    for d in await db.scalars(select(Device).where(Device.user_id == user.id, Device.revoked_at.is_(None))):
        ds = [s for s in states if s.device_id == d.id]
        last = max((s.last_synced_at for s in ds if s.last_synced_at), default=None, key=as_utc)
        devices.append(DeviceSyncOut(device_id=d.id, name=d.name, last_synced_at=last,
                                     sample_count=sum(s.sample_count for s in ds), platform=d.platform))
    last_all = max((s.last_synced_at for s in states if s.last_synced_at), default=None, key=as_utc)
    last_error = await db.scalar(
        select(SyncError).where(SyncError.user_id == user.id).order_by(SyncError.occurred_at.desc()).limit(1)
    )
    # Zustände nach Datentyp über Geräte zusammenfassen
    merged: dict[str, SyncStateOut] = {}
    for s in states:
        cur = merged.get(s.data_type)
        out = SyncStateOut.model_validate(s)
        if cur is None:
            merged[s.data_type] = out
        else:
            cur.sample_count += out.sample_count
            cur.deleted_count += out.deleted_count
            cur.history_complete = cur.history_complete and out.history_complete
            if out.last_synced_at and (cur.last_synced_at is None or as_utc(out.last_synced_at) > as_utc(cur.last_synced_at)):
                cur.last_synced_at = out.last_synced_at
            cur.anchor = None  # Anker sind gerätebezogen und im Gesamtstatus bedeutungslos
    for m in merged.values():
        if len([s for s in states if s.data_type == m.data_type]) > 1:
            m.anchor = None
    return SyncStatusOut(
        total_samples=total or 0, last_synced_at=last_all, types_with_data=types_with_data or 0,
        states=list(merged.values()), devices=devices,
        last_error=SyncErrorOut.model_validate(last_error) if last_error else None,
    )
