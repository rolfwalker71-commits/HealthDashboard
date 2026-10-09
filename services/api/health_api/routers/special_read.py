from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..db import get_session
from ..deps import current_user
from ..sharing import Scope, data_scope
from ..models import ActivitySummary, EcgRecord, User
import uuid

router = APIRouter(tags=["special"])


@router.get("/activity/rings")
async def rings(start: date = Query(alias="from"), end: date = Query(alias="to"),
                scope: Scope = Depends(data_scope), db: AsyncSession = Depends(get_session)):
    scope.require("activity")
    user = scope.user
    rows = await db.scalars(select(ActivitySummary).where(
        ActivitySummary.user_id == user.id, ActivitySummary.day >= start, ActivitySummary.day <= end).order_by(ActivitySummary.day))
    return [dict(day=r.day, active_energy_kcal=r.active_energy_kcal, active_energy_goal=r.active_energy_goal,
                 exercise_min=r.exercise_min, exercise_goal=r.exercise_goal, stand_hours=r.stand_hours, stand_goal=r.stand_goal) for r in rows]


@router.get("/ecg")
async def ecg_list(limit: int = Query(default=50, le=200), user: User = Depends(current_user), db: AsyncSession = Depends(get_session)):
    rows = await db.scalars(select(EcgRecord).where(EcgRecord.user_id == user.id).order_by(EcgRecord.start_at.desc()).limit(limit))
    return [dict(id=r.id, start=r.start_at, classification=r.classification, average_hr=r.average_hr, symptoms=r.symptoms or [],
                 sampling_frequency=r.sampling_frequency, has_waveform=bool(r.voltages_uv)) for r in rows]


@router.get("/ecg/{ecg_id}")
async def ecg_detail(ecg_id: uuid.UUID, user: User = Depends(current_user), db: AsyncSession = Depends(get_session)):
    r = await db.get(EcgRecord, ecg_id)
    if r is None or r.user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "EKG nicht gefunden.")
    return dict(id=r.id, start=r.start_at, classification=r.classification, average_hr=r.average_hr, symptoms=r.symptoms or [],
                sampling_frequency=r.sampling_frequency, voltages_uv=r.voltages_uv or [],
                note="Keine Diagnose. Bei Beschwerden bitte ärztlichen Rat einholen.")
