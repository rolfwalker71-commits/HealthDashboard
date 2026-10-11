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

from ..checkup import build_checkup, metric_name
from ..models import User
from ..models_notify import NotificationEvent
from ..reporting.fmt import lang_of, tz_of
from ..sharing import Scope
from .service import claim, notify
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
    lines = [nt(lang, "checkup.intro", count=len(fresh))]
    lines += [f"• {_item_text(lang, f)}" for f in fresh[:MAX_ITEMS]]
    if len(fresh) > MAX_ITEMS:
        lines.append(nt(lang, "checkup.more", count=len(fresh) - MAX_ITEMS))
    if any(f["see_doctor"] for f in fresh):
        lines.append(nt(lang, "checkup.doctor"))
    lines.append(NOTE_DE if lang == "de" else NOTE_EN)
    n = await notify(db, user, "checkup", nt(lang, "checkup.title"), "\n".join(lines),
                     data=dict(ids=[f["id"] for f in fresh], max_severity=fresh[0]["severity"]),
                     dedupe_key=f"checkup:day:{today.isoformat()}")
    if n is None:  # Art abgeschaltet oder heute schon gemeldet: Befunde bleiben «neu»
        return 0
    for f in fresh:
        await claim(db, user.id, _prefix(f) + today.isoformat())
    return 1
