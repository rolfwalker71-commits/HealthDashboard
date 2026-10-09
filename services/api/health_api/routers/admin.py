import uuid
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from ..config import Settings, get_settings
from ..db import get_session
from ..deps import audit, client_ip, require_admin
from ..models import Family, Invitation, PasswordReset, Session, User
from ..schemas import (
    AdminUserUpdate, FamilyIn, FamilyOut, InvitationCreated, InvitationIn, InvitationOut,
    PasswordResetCreated, UserOut,
)
from ..security import hash_token, new_token

# Administratoren verwalten Konten, sehen aber keine Gesundheitsdaten (Phase 2+ erzwingt das).
router = APIRouter(prefix="/admin", tags=["admin"], dependencies=[Depends(require_admin)])


@router.get("/users", response_model=list[UserOut])
async def list_users(db: AsyncSession = Depends(get_session)):
    return list(await db.scalars(select(User).order_by(User.created_at)))


@router.patch("/users/{user_id}", response_model=UserOut)
async def update_user(
    user_id: uuid.UUID, body: AdminUserUpdate, request: Request,
    admin: User = Depends(require_admin), db: AsyncSession = Depends(get_session),
) -> User:
    user = await db.get(User, user_id)
    if user is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Benutzer nicht gefunden.")
    if user.id == admin.id and (body.is_active is False or body.role == "member"):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Das eigene Konto kann nicht herabgestuft werden.")
    changes = body.model_dump(exclude_none=True)
    for k, v in changes.items():
        setattr(user, k, v)
    if body.is_active is False:
        await db.execute(
            update(Session).where(Session.user_id == user.id, Session.revoked_at.is_(None))
            .values(revoked_at=datetime.now(UTC))
        )
    await audit(db, "admin.user_updated", user_id=admin.id, target_type="user",
                target_id=str(user.id), ip=client_ip(request), **changes)
    await db.commit()
    return user


@router.post("/invitations", response_model=InvitationCreated, status_code=status.HTTP_201_CREATED)
async def create_invitation(
    body: InvitationIn, request: Request,
    admin: User = Depends(require_admin), db: AsyncSession = Depends(get_session),
    settings: Settings = Depends(get_settings),
):
    email = body.email.lower()
    if await db.scalar(select(User.id).where(User.email == email)):
        raise HTTPException(status.HTTP_409_CONFLICT, "Für diese E-Mail existiert bereits ein Konto.")
    if body.family_id and await db.get(Family, body.family_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Familie nicht gefunden.")
    token = new_token()
    inv = Invitation(
        email=email, role=body.role, family_id=body.family_id, invited_by=admin.id,
        token_hash=hash_token(token),
        expires_at=datetime.now(UTC) + timedelta(days=settings.invitation_days),
    )
    db.add(inv)
    await audit(db, "admin.invitation_created", user_id=admin.id, target_type="invitation",
                ip=client_ip(request), role=body.role)
    await db.commit()
    return InvitationCreated(**InvitationOut.model_validate(inv).model_dump(), token=token)


@router.get("/invitations", response_model=list[InvitationOut])
async def list_invitations(db: AsyncSession = Depends(get_session)):
    return list(await db.scalars(select(Invitation).order_by(Invitation.created_at.desc())))


@router.delete("/invitations/{invitation_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_invitation(invitation_id: uuid.UUID, db: AsyncSession = Depends(get_session)) -> None:
    inv = await db.get(Invitation, invitation_id)
    if inv is None or inv.accepted_at is not None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Einladung nicht gefunden.")
    await db.delete(inv)
    await db.commit()


@router.post("/users/{user_id}/password-reset", response_model=PasswordResetCreated)
async def create_password_reset(
    user_id: uuid.UUID, request: Request,
    admin: User = Depends(require_admin), db: AsyncSession = Depends(get_session),
    settings: Settings = Depends(get_settings),
):
    """Erzeugt einen einmaligen Zurücksetzen-Token (ohne SMTP-Abhängigkeit); der Admin gibt ihn weiter."""
    if await db.get(User, user_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Benutzer nicht gefunden.")
    token = new_token()
    expires = datetime.now(UTC) + timedelta(minutes=settings.password_reset_minutes)
    db.add(PasswordReset(user_id=user_id, token_hash=hash_token(token), expires_at=expires))
    await audit(db, "admin.password_reset_created", user_id=admin.id, target_type="user",
                target_id=str(user_id), ip=client_ip(request))
    await db.commit()
    return PasswordResetCreated(token=token, expires_at=expires)


@router.get("/families", response_model=list[FamilyOut])
async def list_families(db: AsyncSession = Depends(get_session)):
    return list(await db.scalars(select(Family).order_by(Family.created_at)))


@router.post("/families", response_model=FamilyOut, status_code=status.HTTP_201_CREATED)
async def create_family(body: FamilyIn, db: AsyncSession = Depends(get_session)) -> Family:
    fam = Family(name=body.name)
    db.add(fam)
    await db.commit()
    return fam
