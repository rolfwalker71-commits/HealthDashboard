"""Gemeinsame Bausteine der Upload-Endpunkte: Gerätsprüfung, Idempotenz, Zustandsfortschreibung."""
import uuid
from datetime import UTC, datetime

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from .models import Device, SyncBatch, SyncState, User
from .schemas import BatchOut


async def own_device(db: AsyncSession, user: User, device_id: uuid.UUID) -> Device:
    device = await db.get(Device, device_id)
    if device is None or device.user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Gerät nicht gefunden.")
    if device.revoked_at is not None:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Dieses Gerät wurde widerrufen.")
    return device


async def previous_batch(db: AsyncSession, user: User, batch_id: uuid.UUID) -> BatchOut | None:
    prev = await db.get(SyncBatch, batch_id)
    if prev is None:
        return None
    if prev.user_id != user.id:
        raise HTTPException(status.HTTP_409_CONFLICT, "Batch-ID bereits vergeben.")
    return BatchOut(batch_id=prev.id, duplicate=True, received=prev.sample_count,
                    inserted=prev.inserted_count, deleted=prev.deleted_count)


async def record_batch(
    db: AsyncSession, user: User, device: Device, *, batch_id: uuid.UUID, data_type: str,
    received: int, inserted: int, deleted: int, anchor: str | None, history_complete: bool,
) -> None:
    now = datetime.now(UTC)
    state = await db.scalar(select(SyncState).where(SyncState.device_id == device.id, SyncState.data_type == data_type))
    if state is None:
        state = SyncState(user_id=user.id, device_id=device.id, data_type=data_type,
                          history_complete=False, sample_count=0, deleted_count=0)
        db.add(state)
    state.sample_count = (state.sample_count or 0) + inserted
    state.deleted_count = (state.deleted_count or 0) + deleted
    if anchor is not None:
        state.anchor = anchor
    state.history_complete = state.history_complete or history_complete
    state.last_synced_at = now
    device.last_seen_at = now
    db.add(SyncBatch(id=batch_id, user_id=user.id, device_id=device.id, data_type=data_type,
                     sample_count=received, inserted_count=inserted, deleted_count=deleted))
