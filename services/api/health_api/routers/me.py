import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from ..db import get_session
from ..deps import audit, current_user
from ..models import Device, Family, FamilyMember, Session, User
from ..schemas import DeviceIn, DeviceOut, FamilyOut, UserOut, UserUpdate

router = APIRouter(prefix="/me", tags=["me"])


@router.get("", response_model=UserOut)
async def me(user: User = Depends(current_user)) -> User:
    return user


@router.patch("", response_model=UserOut)
async def update_me(
    body: UserUpdate, user: User = Depends(current_user), db: AsyncSession = Depends(get_session)
) -> User:
    for k, v in body.model_dump(exclude_none=True).items():
        setattr(user, k, v)
    await db.commit()
    return user


@router.get("/families", response_model=list[FamilyOut])
async def my_families(user: User = Depends(current_user), db: AsyncSession = Depends(get_session)):
    rows = await db.scalars(
        select(Family).join(FamilyMember, FamilyMember.family_id == Family.id)
        .where(FamilyMember.user_id == user.id)
    )
    return list(rows)


@router.get("/devices", response_model=list[DeviceOut])
async def list_devices(user: User = Depends(current_user), db: AsyncSession = Depends(get_session)):
    rows = await db.scalars(
        select(Device).where(Device.user_id == user.id).order_by(Device.created_at.desc())
    )
    return list(rows)


@router.post("/devices", response_model=DeviceOut, status_code=status.HTTP_201_CREATED)
async def register_device(
    body: DeviceIn, user: User = Depends(current_user), db: AsyncSession = Depends(get_session)
) -> Device:
    device = Device(user_id=user.id, last_seen_at=datetime.now(UTC), **body.model_dump())
    db.add(device)
    await db.commit()
    return device


@router.delete("/devices/{device_id}", status_code=status.HTTP_204_NO_CONTENT)
async def revoke_device(
    device_id: uuid.UUID, user: User = Depends(current_user), db: AsyncSession = Depends(get_session)
) -> None:
    device = await db.get(Device, device_id)
    if device is None or device.user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Gerät nicht gefunden.")
    now = datetime.now(UTC)
    device.revoked_at = device.revoked_at or now
    await db.execute(
        update(Session).where(Session.device_id == device.id, Session.revoked_at.is_(None))
        .values(revoked_at=now)
    )
    await audit(db, "device.revoked", user_id=user.id, target_type="device", target_id=str(device.id))
    await db.commit()


@router.get("/sessions")
async def list_sessions(user: User = Depends(current_user), db: AsyncSession = Depends(get_session)):
    now = datetime.now(UTC)
    rows = await db.scalars(
        select(Session).where(
            Session.user_id == user.id, Session.revoked_at.is_(None), Session.expires_at > now
        )
    )
    return [
        {"chain_id": s.chain_id, "device_id": s.device_id, "user_agent": s.user_agent,
         "created_at": s.created_at, "expires_at": s.expires_at}
        for s in rows
    ]


@router.delete("/sessions/{chain_id}", status_code=status.HTTP_204_NO_CONTENT)
async def revoke_session(
    chain_id: uuid.UUID, user: User = Depends(current_user), db: AsyncSession = Depends(get_session)
) -> None:
    await db.execute(
        update(Session)
        .where(Session.chain_id == chain_id, Session.user_id == user.id, Session.revoked_at.is_(None))
        .values(revoked_at=datetime.now(UTC))
    )
    await db.commit()
