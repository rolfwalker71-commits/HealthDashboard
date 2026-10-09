"""Berichtszeiträume in der Zeitzone des Benutzers."""
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

MAX_CUSTOM_DAYS = 400


class PeriodError(ValueError):
    pass


def local_today(tz: ZoneInfo, now: datetime | None = None) -> date:
    n = now or datetime.now(tz)
    return n.astimezone(tz).date() if n.tzinfo else n.date()


def last_full_week(today: date) -> tuple[date, date]:
    """Letzte vollständige Kalenderwoche (Montag bis Sonntag) vor `today`."""
    monday = today - timedelta(days=today.weekday())
    return monday - timedelta(days=7), monday - timedelta(days=1)


def last_full_month(today: date) -> tuple[date, date]:
    first = today.replace(day=1)
    end = first - timedelta(days=1)
    return end.replace(day=1), end


def previous_period(kind: str, start: date, end: date) -> tuple[date, date]:
    """Vorperiode für den Trendvergleich: Vorwoche, Vormonat bzw. gleich lange Spanne davor."""
    if kind == "monthly" and start.day == 1:
        return last_full_month(start)
    days = (end - start).days + 1
    pe = start - timedelta(days=1)
    return pe - timedelta(days=days - 1), pe


def resolve_period(kind: str, start: date | None, end: date | None, today: date) -> tuple[date, date]:
    if kind == "weekly":
        return last_full_week(today)
    if kind == "monthly":
        return last_full_month(today)
    if kind != "custom":
        raise PeriodError("kind")
    if start is None or end is None:
        raise PeriodError("missing")
    if end < start:
        raise PeriodError("order")
    if (end - start).days + 1 > MAX_CUSTOM_DAYS:
        raise PeriodError("too_long")
    if end > today:
        raise PeriodError("future")
    return start, end
