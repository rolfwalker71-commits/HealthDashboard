"""Berichte: erzeugen, auflisten, ansehen, exportieren (PDF/CSV/JSON), Zeitpläne."""
import uuid

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..db import get_session
from ..deps import current_user
from ..models import User
from ..models_reports import Report
from ..reporting.exports import render_csv, render_json
from ..reporting.pdf import render_pdf
from ..reporting.periods import PeriodError
from ..reporting.service import SCHEDULE_KINDS, create_report, get_schedules
from ..schemas_reports import ReportCreate, ReportOut, ReportSummary, SchedulesIn, SchedulesOut

router = APIRouter(prefix="/reports", tags=["reports"])

PERIOD_ERRORS = {
    "missing": "Für einen freien Zeitraum werden Start und Ende benötigt.",
    "order": "Das Ende darf nicht vor dem Start liegen.",
    "too_long": "Der Zeitraum darf höchstens 400 Tage umfassen.",
    "future": "Das Ende darf nicht in der Zukunft liegen.",
    "kind": "Ungültige Berichtsart.",
}


def _summary(r: Report) -> ReportSummary:
    return ReportSummary(id=r.id, kind=r.kind, title=r.title, period_start=r.period_start, period_end=r.period_end,
                         created_at=r.created_at, status=r.status, data_as_of=r.data_as_of,
                         has_ai_comment=bool(r.ai_comment), automatic=r.auto_key is not None)


def _out(r: Report) -> ReportOut:
    return ReportOut(**_summary(r).model_dump(), data=r.data, ai_comment=r.ai_comment)


async def _own(db: AsyncSession, user: User, report_id: uuid.UUID) -> Report:
    r = await db.get(Report, report_id)
    if r is None or r.user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Bericht nicht gefunden.")
    return r


def _filename(r: Report, ext: str) -> str:
    return f'attachment; filename="bericht-{r.period_start.isoformat()}_{r.period_end.isoformat()}.{ext}"'


@router.post("", response_model=ReportOut, status_code=status.HTTP_201_CREATED)
async def create(body: ReportCreate, user: User = Depends(current_user), db: AsyncSession = Depends(get_session)):
    try:
        report = await create_report(db, user, body.kind, body.start, body.end, include_ai=body.include_ai)
    except PeriodError as e:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, PERIOD_ERRORS.get(str(e), "Ungültiger Zeitraum.")) from None
    assert report is not None
    await db.commit()
    return _out(report)


@router.get("", response_model=list[ReportSummary])
async def list_reports(limit: int = 100, user: User = Depends(current_user), db: AsyncSession = Depends(get_session)):
    rows = await db.scalars(select(Report).where(Report.user_id == user.id).order_by(Report.created_at.desc()).limit(min(max(limit, 1), 500)))
    return [_summary(r) for r in rows]


@router.get("/schedules", response_model=SchedulesOut)
async def read_schedules(user: User = Depends(current_user), db: AsyncSession = Depends(get_session)):
    rows = await get_schedules(db, user.id)
    return SchedulesOut(schedules=[dict(kind=k, enabled=rows[k].enabled, include_ai=rows[k].include_ai, last_run_at=rows[k].last_run_at)
                                   for k in SCHEDULE_KINDS])


@router.put("/schedules", response_model=SchedulesOut)
async def write_schedules(body: SchedulesIn, user: User = Depends(current_user), db: AsyncSession = Depends(get_session)):
    rows = await get_schedules(db, user.id)
    for item in body.schedules:
        row = rows[item.kind]
        row.enabled, row.include_ai = item.enabled, item.include_ai
        db.add(row)
    await db.commit()
    return await read_schedules(user, db)


@router.get("/{report_id}", response_model=ReportOut)
async def read(report_id: uuid.UUID, user: User = Depends(current_user), db: AsyncSession = Depends(get_session)):
    return _out(await _own(db, user, report_id))


@router.delete("/{report_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete(report_id: uuid.UUID, user: User = Depends(current_user), db: AsyncSession = Depends(get_session)) -> None:
    await db.delete(await _own(db, user, report_id))
    await db.commit()


@router.get("/{report_id}/pdf")
async def pdf(report_id: uuid.UUID, user: User = Depends(current_user), db: AsyncSession = Depends(get_session)):
    r = await _own(db, user, report_id)
    return Response(render_pdf(r, user), media_type="application/pdf", headers={"Content-Disposition": _filename(r, "pdf")})


@router.get("/{report_id}/csv")
async def csv_export(report_id: uuid.UUID, user: User = Depends(current_user), db: AsyncSession = Depends(get_session)):
    r = await _own(db, user, report_id)
    return Response(render_csv(r, user), media_type="text/csv; charset=utf-8", headers={"Content-Disposition": _filename(r, "csv")})


@router.get("/{report_id}/json")
async def json_export(report_id: uuid.UUID, user: User = Depends(current_user), db: AsyncSession = Depends(get_session)):
    r = await _own(db, user, report_id)
    return Response(render_json(r), media_type="application/json", headers={"Content-Disposition": _filename(r, "json")})
