import os

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import FileResponse
from pydantic import BaseModel
from starlette.background import BackgroundTask
import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from ..account import active_admin_count, append_ledger, build_export, delete_user
from ..config import Settings, get_settings
from ..db import get_session
from ..deps import audit, client_ip, current_user, get_limiter, require_admin
from ..models import User
from ..ratelimit import RateLimiter
from ..security import verify_password

router = APIRouter(tags=["account"])


class DeleteIn(BaseModel):
    password: str


@router.get("/me/export")
async def export_my_data(
    request: Request, user: User = Depends(current_user), db: AsyncSession = Depends(get_session),
    limiter: RateLimiter = Depends(get_limiter),
):
    """Alle eigenen Daten als ZIP (JSON Lines). Höchstens 3 Exporte pro Stunde."""
    if not await limiter.hit(f"export:{user.id}", 3, 3600):
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Zu viele Exporte. Bitte später erneut versuchen.")
    path, counts = await build_export(db, user)
    await audit(db, "account.export", user_id=user.id, ip=client_ip(request), tables=len(counts))
    await db.commit()
    return FileResponse(path, media_type="application/zip", filename="health-export.zip",
                        background=BackgroundTask(os.unlink, path))


@router.delete("/me", status_code=status.HTTP_204_NO_CONTENT)
async def delete_my_account(
    body: DeleteIn, request: Request, user: User = Depends(current_user), db: AsyncSession = Depends(get_session),
    settings: Settings = Depends(get_settings),
) -> None:
    """Löscht das Konto samt ALLEN Daten unwiderruflich (Passwort zur Bestätigung nötig)."""
    if not verify_password(user.password_hash, body.password):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Das Passwort ist falsch.")
    if user.role == "admin" and await active_admin_count(db) <= 1:
        raise HTTPException(status.HTTP_409_CONFLICT, "Du bist der letzte Administrator. Ernenne zuerst eine andere Person.")
    uid, ip = user.id, client_ip(request)
    append_ledger(settings.deletion_ledger, uid)
    await delete_user(db, uid)
    await audit(db, "account.deleted", target_type="user", target_id=str(uid), ip=ip)
    await db.commit()


@router.delete("/admin/users/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
async def admin_delete_user(
    user_id: uuid.UUID, request: Request, admin: User = Depends(require_admin), db: AsyncSession = Depends(get_session),
    settings: Settings = Depends(get_settings),
) -> None:
    """Administration löscht ein fremdes Konto samt allen Daten (ohne Einsicht in die Daten)."""
    if user_id == admin.id:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Das eigene Konto wird über «Konto löschen» entfernt.")
    target = await db.get(User, user_id)
    if target is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Benutzer nicht gefunden.")
    append_ledger(settings.deletion_ledger, user_id)
    await delete_user(db, user_id)
    await audit(db, "admin.user_deleted", user_id=admin.id, target_type="user", target_id=str(user_id), ip=client_ip(request))
    await db.commit()
