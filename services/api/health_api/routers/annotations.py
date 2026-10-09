"""Notizen/Ereignisse zu einem Tag (nur eigene, nie für andere sichtbar)."""
import uuid
from datetime import date, datetime

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..db import get_session
from ..deps import current_user
from ..models import User
from ..models_insights import Annotation

router = APIRouter(prefix="/annotations", tags=["annotations"])
MAX_PER_USER = 2000


class AnnotationIn(BaseModel):
    day: date
    title: str = Field(min_length=1, max_length=120)
    note: str | None = Field(default=None, max_length=1000)
    color: str | None = Field(default=None, pattern=r"^#[0-9a-fA-F]{6}$")


class AnnotationPatch(BaseModel):
    day: date | None = None
    title: str | None = Field(default=None, min_length=1, max_length=120)
    note: str | None = Field(default=None, max_length=1000)
    color: str | None = Field(default=None, pattern=r"^#[0-9a-fA-F]{6}$")


class AnnotationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    day: date
    title: str
    note: str | None
    color: str | None
    created_at: datetime


async def _own(db: AsyncSession, user: User, annotation_id: uuid.UUID) -> Annotation:
    a = await db.get(Annotation, annotation_id)
    if a is None or a.user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Notiz nicht gefunden.")
    return a


@router.get("", response_model=list[AnnotationOut])
async def list_annotations(start: date | None = Query(default=None, alias="from"), end: date | None = Query(default=None, alias="to"),
                           user: User = Depends(current_user), db: AsyncSession = Depends(get_session)):
    q = select(Annotation).where(Annotation.user_id == user.id)
    if start:
        q = q.where(Annotation.day >= start)
    if end:
        q = q.where(Annotation.day <= end)
    return list(await db.scalars(q.order_by(Annotation.day.desc()).limit(MAX_PER_USER)))


@router.post("", response_model=AnnotationOut, status_code=status.HTTP_201_CREATED)
async def create_annotation(body: AnnotationIn, user: User = Depends(current_user), db: AsyncSession = Depends(get_session)):
    count = len(list(await db.scalars(select(Annotation.id).where(Annotation.user_id == user.id).limit(MAX_PER_USER))))
    if count >= MAX_PER_USER:
        raise HTTPException(status.HTTP_409_CONFLICT, "Zu viele Notizen.")
    a = Annotation(user_id=user.id, **body.model_dump())
    db.add(a)
    await db.commit()
    await db.refresh(a)
    return a


@router.put("/{annotation_id}", response_model=AnnotationOut)
async def update_annotation(annotation_id: uuid.UUID, body: AnnotationPatch, user: User = Depends(current_user),
                            db: AsyncSession = Depends(get_session)):
    a = await _own(db, user, annotation_id)
    for k, v in body.model_dump(exclude_unset=True).items():
        if k in ("day", "title") and v is None:
            continue
        setattr(a, k, v)
    await db.commit()
    await db.refresh(a)
    return a


@router.delete("/{annotation_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_annotation(annotation_id: uuid.UUID, user: User = Depends(current_user), db: AsyncSession = Depends(get_session)):
    await db.delete(await _own(db, user, annotation_id))
    await db.commit()
