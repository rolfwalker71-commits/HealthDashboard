"""Erzeugen von Berichten (manuell und geplant)."""
import logging
from datetime import UTC, date, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from ..models import User
from ..models_reports import Report, ReportSchedule
from .data import build_report_data, data_as_of
from .fmt import fmt_date, lang_of, tz_of
from .periods import last_full_month, last_full_week, local_today, previous_period, resolve_period
from .texts import tr

log = logging.getLogger("health_api.reports")
SCHEDULE_KINDS = ("weekly", "monthly")


async def _ai_comment(db: AsyncSession, user: User, data: dict, lang: str) -> str | None:
    try:
        from health_api.ai.report_comment import generate_report_comment  # vom KI-Modul bereitgestellt
    except ImportError:
        return None
    try:
        return await generate_report_comment(db, user, data, lang) or None
    except Exception as e:  # Kommentar ist optional; keine Inhalte loggen
        log.warning("KI-Kommentar nicht verfügbar (%s)", type(e).__name__)
        return None


async def create_report(db: AsyncSession, user: User, kind: str, start: date | None = None, end: date | None = None,
                        include_ai: bool = False, auto: bool = False, today: date | None = None) -> Report | None:
    """Erzeugt und speichert einen Bericht. Bei `auto` höchstens einer je Benutzer und Periode (sonst None)."""
    tz = tz_of(user)
    ps, pe = resolve_period(kind, start, end, today or local_today(tz))
    key = f"{kind}:{ps.isoformat()}:{pe.isoformat()}" if auto else None
    if key and await db.scalar(select(Report.id).where(Report.user_id == user.id, Report.auto_key == key)):
        return None
    lang = lang_of(user)
    data = await build_report_data(db, user, kind, ps, pe, previous_period(kind, ps, pe))
    report = Report(
        user_id=user.id, kind=kind, period_start=ps, period_end=pe, status="ready", data=data, auto_key=key,
        title=f"{tr(lang, 'title.' + kind)} {fmt_date(ps)} – {fmt_date(pe)}", data_as_of=await data_as_of(db, user),
    )
    if include_ai:
        report.ai_comment = await _ai_comment(db, user, data, lang)
    db.add(report)
    try:
        await db.flush()
    except IntegrityError:  # parallel erzeugt
        await db.rollback()
        return None
    return report


async def get_schedules(db: AsyncSession, user_id) -> dict[str, ReportSchedule]:
    rows = {r.kind: r for r in await db.scalars(select(ReportSchedule).where(ReportSchedule.user_id == user_id))}
    for k in SCHEDULE_KINDS:
        rows.setdefault(k, ReportSchedule(user_id=user_id, kind=k, enabled=False, include_ai=False))
    return rows


def due_period(kind: str, now_local: datetime) -> tuple[date, date] | None:
    """Letzte vollständige Periode, falls ihr Auslöser (Montag bzw. 1. des Monats, ab 04:00) höchstens 2 Tage her ist."""
    today = now_local.date()
    ps, pe = last_full_week(today) if kind == "weekly" else last_full_month(today)
    trigger = datetime.combine(pe + timedelta(days=1), datetime.min.time().replace(hour=4), tzinfo=now_local.tzinfo)
    return (ps, pe) if trigger <= now_local < trigger + timedelta(days=2) else None


async def run_scheduled(db: AsyncSession, now: datetime | None = None) -> list[Report]:
    """Erzeugt fällige automatische Berichte (idempotent) und meldet «Bericht fertig»."""
    from ..notify.service import notify
    from ..notify.texts import nt

    now = now or datetime.now(UTC)
    created: list[Report] = []
    rows = list(await db.scalars(select(ReportSchedule).where(ReportSchedule.enabled.is_(True))))
    for sch in rows:
        user = await db.get(User, sch.user_id)
        if user is None or not user.is_active or sch.kind not in SCHEDULE_KINDS:
            continue
        due = due_period(sch.kind, now.astimezone(tz_of(user)))
        if due is None:
            continue
        try:
            report = await create_report(db, user, sch.kind, due[0], due[1], include_ai=sch.include_ai, auto=True,
                                         today=now.astimezone(tz_of(user)).date())
            if report is None:
                continue
            sch.last_run_at = now
            lang = lang_of(user)
            await notify(db, user, "report_ready", nt(lang, "report_ready.title"), tr(lang, f"n.report_ready.{sch.kind}"),
                         data=dict(report_id=str(report.id), report_kind=sch.kind),
                         push_text=nt(lang, f"push.report_ready.{sch.kind}"), dedupe_key=f"report:{report.id}")
            await db.commit()
            created.append(report)
        except Exception as e:  # ein Benutzer darf die anderen nicht blockieren; keine Inhalte loggen
            await db.rollback()
            log.error("Geplanter Bericht fehlgeschlagen (%s)", type(e).__name__)
    return created
