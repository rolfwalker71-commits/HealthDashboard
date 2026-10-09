"""Anzeigeformate: Datum dd.MM.yyyy, Zeit HH:mm (24 h), Schweizer Zahlenformat (Tausendertrenner ’, Dezimalpunkt)."""
import math
from datetime import date, datetime
from zoneinfo import ZoneInfo

from ..aggregate import user_tz
from ..models import User, as_utc

APOSTROPHE = "’"


def lang_of(user: User) -> str:
    return "en" if (user.locale or "").lower().startswith("en") else "de"


def fmt_num(v: float | int | None, digits: int = 1) -> str:
    if v is None or not math.isfinite(v):
        return "–"
    fixed = f"{abs(v):.{digits}f}"
    integer, _, frac = fixed.partition(".")
    grouped = ""
    while len(integer) > 3:
        grouped = APOSTROPHE + integer[-3:] + grouped
        integer = integer[:-3]
    grouped = integer + grouped
    frac = frac.rstrip("0")
    sign = "-" if v < 0 and float(fixed) != 0 else ""
    return f"{sign}{grouped}{'.' + frac if frac else ''}"


def fmt_date(d: date | datetime) -> str:
    return d.strftime("%d.%m.%Y")


def fmt_dt(dt: datetime | None, tz: ZoneInfo) -> str:
    if dt is None:
        return "–"
    return as_utc(dt).astimezone(tz).strftime("%d.%m.%Y %H:%M")


def fmt_hours(h: float | None) -> str:
    if h is None:
        return "–"
    m = round(h * 60)
    return f"{m // 60} h {m % 60:02d} min"


def tz_of(user: User) -> ZoneInfo:
    return user_tz(user)
