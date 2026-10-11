"""Tagesform, Trainingsbelastung, auffällige Zusammenhänge und Wochenrückblick (alle lesend, freigabegeprüft)."""
from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from ..checkup import build_checkup
from ..db import get_session
from ..insights import (
    correlation_scan, daily_form, today_of, training_load, trend_signals, weekly_summary, _monday,
)
from ..sharing import WORKOUT, Scope, data_scope

router = APIRouter(prefix="/insights", tags=["insights"])


@router.get("/daily-form")
async def get_daily_form(day: date | None = Query(default=None, alias="date"), scope: Scope = Depends(data_scope),
                         db: AsyncSession = Depends(get_session)):
    """Tagesform 0–100 (50 = wie üblich) samt Vortag und auffälligen Entwicklungen."""
    d = day or today_of(scope.user)
    cur = await daily_form(db, scope, d)
    prev = await daily_form(db, scope, d - timedelta(days=1))
    return dict(**cur, previous_score=prev["score"], signals=await trend_signals(db, scope, d),
                note="statistical_only")


@router.get("/training-load")
async def get_training_load(weeks: int = Query(default=12, ge=4, le=26), scope: Scope = Depends(data_scope),
                            db: AsyncSession = Depends(get_session)):
    scope.require(WORKOUT)
    return await training_load(db, scope, weeks)


@router.get("/correlations")
async def get_correlations(days: int = Query(default=90, ge=30, le=365), scope: Scope = Depends(data_scope),
                           db: AsyncSession = Depends(get_session)):
    """Automatisch gefundene Zusammenhänge (|r| ≥ 0,4, p ≤ 0,05, mindestens 20 gemeinsame Tage). Keine Ursache-Wirkung-Aussage."""
    return dict(items=await correlation_scan(db, scope, days), days=days, note="causation_warning")


@router.get("/weekly-summary")
async def get_weekly_summary(week_start: date | None = Query(default=None), scope: Scope = Depends(data_scope),
                             db: AsyncSession = Depends(get_session)):
    """Standard: die letzte vollständige Woche (Montag bis Sonntag)."""
    ws = week_start or (_monday(today_of(scope.user)) - timedelta(days=7))
    if ws.weekday() != 0:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "week_start muss ein Montag sein.")
    return await weekly_summary(db, scope, ws)


@router.get("/checkup")
async def get_checkup(scope: Scope = Depends(data_scope), db: AsyncSession = Depends(get_session)):
    """Check-up über alle nicht sensiblen Bereiche: Befunde mit Schweregrad, Belegen und Hilfestellungen (Schlüssel für feste Texte)."""
    return await build_checkup(db, scope)
