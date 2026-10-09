"""Ziele: anlegen, ändern, löschen und Fortschritt je Periode."""
import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..db import get_session
from ..deps import current_user
from ..models import User
from ..models_notify import Goal
from ..notify.goals import goal_progress, metric_agg
from ..reporting.fmt import tz_of
from ..schemas_notify import GoalIn, GoalOut, GoalUpdate

router = APIRouter(prefix="/goals", tags=["goals"])
MAX_GOALS = 50


async def _own(db: AsyncSession, user: User, goal_id: uuid.UUID) -> Goal:
    g = await db.get(Goal, goal_id)
    if g is None or g.user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Ziel nicht gefunden.")
    return g


@router.get("", response_model=list[GoalOut])
async def list_goals(user: User = Depends(current_user), db: AsyncSession = Depends(get_session)):
    return list(await db.scalars(select(Goal).where(Goal.user_id == user.id).order_by(Goal.created_at)))


@router.post("", response_model=GoalOut, status_code=status.HTTP_201_CREATED)
async def create_goal(body: GoalIn, user: User = Depends(current_user), db: AsyncSession = Depends(get_session)):
    if metric_agg(body.metric) is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Für diese Kennzahl können keine Ziele gesetzt werden.")
    if len(list(await db.scalars(select(Goal.id).where(Goal.user_id == user.id)))) >= MAX_GOALS:
        raise HTTPException(status.HTTP_409_CONFLICT, "Maximale Anzahl Ziele erreicht.")
    goal = Goal(user_id=user.id, **body.model_dump())
    db.add(goal)
    await db.commit()
    return goal


@router.get("/progress")
async def progress(user: User = Depends(current_user), db: AsyncSession = Depends(get_session)):
    today = datetime.now(UTC).astimezone(tz_of(user)).date()
    goals = await db.scalars(select(Goal).where(Goal.user_id == user.id).order_by(Goal.created_at))
    return [await goal_progress(db, user, g, today) for g in goals]


@router.put("/{goal_id}", response_model=GoalOut)
async def update_goal(goal_id: uuid.UUID, body: GoalUpdate, user: User = Depends(current_user), db: AsyncSession = Depends(get_session)):
    goal = await _own(db, user, goal_id)
    for k, v in body.model_dump(exclude_none=True).items():
        setattr(goal, k, v)
    await db.commit()
    return goal


@router.delete("/{goal_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_goal(goal_id: uuid.UUID, user: User = Depends(current_user), db: AsyncSession = Depends(get_session)) -> None:
    await db.delete(await _own(db, user, goal_id))
    await db.commit()
