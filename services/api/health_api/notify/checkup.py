"""Check-up als Mitteilung: meldet neue Auffälligkeiten (Schweregrad «Beachten» oder «Genauer ansehen») einmal am Tag.

- Frühestens ab 08:00 Ortszeit der Person, höchstens eine Mitteilung je Tag; mehrere Befunde werden zu einer Mitteilung gebündelt.
- «Neu» heisst: Derselbe Befund mit demselben Schweregrad wurde in den letzten 7 Tagen («genauer ansehen») bzw. 21 Tagen («beachten»)
  nicht gemeldet. Eine Verschärfung (beachten → genauer ansehen) meldet sofort erneut.
- Einzelne Entwicklungen von Ruhepuls, HRV, Gewicht und Schlafdauer meldet schon die Art «trend»; hier erscheinen sie nur als Teil
  eines Musters, damit nichts doppelt kommt.
- Text und Push enthalten keine Messwerte, nur Namen und Richtung (statistische Orientierung, keine medizinische Beurteilung)."""
from datetime import date, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..ai.checkup_report import generate_checkup_report
from ..checkup import build_checkup, localize_checkup, metric_name
from ..models import User
from ..models_notify import NotificationEvent
from ..reporting.fmt import lang_of, tz_of
from ..sharing import Scope
from .service import claim, load_settings, notify
from .texts import NOTE_DE, NOTE_EN, T, nt

SEND_FROM_HOUR = 8
COOLDOWN_DAYS = {"attention": 7, "notice": 21}
MAX_ITEMS = 3
COVERED_BY_TREND = {"resting_hr", "hrv", "weight", "sleep_h"}


def _prefix(finding: dict) -> str:
    return f"checkup:{finding['id']}:{finding['severity']}:"


async def _last_sent(db: AsyncSession, user_id, prefix: str) -> date | None:
    keys = await db.scalars(select(NotificationEvent.key).where(NotificationEvent.user_id == user_id, NotificationEvent.key.like(prefix + "%")))
    days = []
    for k in keys:
        try:
            days.append(date.fromisoformat(k[len(prefix):]))
        except ValueError:
            continue
    return max(days, default=None)


def _item_text(lang: str, f: dict) -> str:
    names = ", ".join(metric_name(t, lang) for t in f["types"])
    if f["id"].startswith("trend:"):
        return nt(lang, f"checkup.trend.{f['evidence'].get('direction', 'up')}", metric=names)
    key = "checkup.item." + f["id"].replace(":", "_")
    if key not in T.get(lang, T["de"]):
        return nt(lang, "checkup.item.other", area=nt(lang, f"area.{f['area']}"))
    return nt(lang, key, metrics=names)


async def _report_sent(db: AsyncSession, user: User, today: date) -> bool:
    """Der Tag ist verbraucht (Bericht oder fester Text schon gesendet bzw. Art abgeschaltet): kein zweiter Versand."""
    return await _last_sent(db, user.id, "checkup:day:") == today


async def send_checkup(db: AsyncSession, user: User, now: datetime) -> int:
    local = now.astimezone(tz_of(user))
    if local.hour < SEND_FROM_HOUR:
        return 0
    today = local.date()
    if await _last_sent(db, user.id, "checkup:day:") == today:  # heute schon geprüft: spart die Auswertung bei stündlichem Lauf
        return 0
    result = await build_checkup(db, Scope(user=user, viewer=user), today)
    fresh = []
    for f in result["findings"]:
        if f["severity"] not in COOLDOWN_DAYS:
            continue
        if f["id"].startswith("trend:") and f["metrics"][0] in COVERED_BY_TREND:
            continue
        last = await _last_sent(db, user.id, _prefix(f))
        if last is not None and (today - last) < timedelta(days=COOLDOWN_DAYS[f["severity"]]):
            continue
        fresh.append(f)
    if not fresh:
        return 0
    lang = lang_of(user)
    data = dict(ids=[f["id"] for f in fresh], max_severity=fresh[0]["severity"])
    day_key = f"checkup:day:{today.isoformat()}"
    n = None
    if (await load_settings(db, user.id))["checkup_report"]["enabled"]:
        positives = [f for f in result["findings"] if f["severity"] == "positive"][:2]
        payload = localize_checkup(result, lang, fresh + positives)
        payload.pop("coverage", None)
        text = await generate_checkup_report(db, user, payload, lang)
        if text:
            if any(f["see_doctor"] for f in fresh) and "arzt" not in text.lower() and "doctor" not in text.lower():
                text += "\n\n" + nt(lang, "checkup.doctor")
            note = NOTE_DE if lang == "de" else NOTE_EN
            n = await notify(db, user, "checkup_report", nt(lang, "checkup_report.title"), f"{text}\n\n{note}",
                             data={**data, "ai": True}, dedupe_key=day_key)
    if n is None and not await _report_sent(db, user, today):
        lines = [nt(lang, "checkup.intro", count=len(fresh))]
        lines += [f"• {_item_text(lang, f)}" for f in fresh[:MAX_ITEMS]]
        if len(fresh) > MAX_ITEMS:
            lines.append(nt(lang, "checkup.more", count=len(fresh) - MAX_ITEMS))
        if any(f["see_doctor"] for f in fresh):
            lines.append(nt(lang, "checkup.doctor"))
        lines.append(NOTE_DE if lang == "de" else NOTE_EN)
        n = await notify(db, user, "checkup", nt(lang, "checkup.title"), "\n".join(lines), data=data, dedupe_key=day_key)
    if n is None:  # Art abgeschaltet oder heute schon gemeldet: Befunde bleiben «neu»
        return 0
    for f in fresh:
        await claim(db, user.id, _prefix(f) + today.isoformat())
    return 1
