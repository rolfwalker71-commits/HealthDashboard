"""Tagesaggregation der Rohdaten.

Regeln:
- Tag = Kalendertag des Sample-Beginns in der Zeitzone des Benutzers.
- Kumulative Typen (aggregation == "sum", z. B. Schritte): Mehrere Quellen (iPhone, Apple Watch,
  Drittanbieter) zählen dieselben Bewegungen. Pro Tag wird deshalb EINE primäre Quelle gewählt
  (bevorzugt eine «Watch», sonst die Quelle mit der grössten Summe); die übrigen werden nicht addiert. Die Herkunftsangabe nennt trotzdem alle liefernden Plattformen.
- Diskrete Typen (avg/latest): Statistik über alle Samples des Tages.
- Fehlende Tage erzeugen keine Zeile (nicht als 0 interpretieren).
Alles ist aus den Rohdaten reproduzierbar (`rebuild_user`).
"""
from collections import defaultdict
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from .catalog import types_by_id
from .origin import union
from .platform_filter import ALL
from .models import DailyAggregate, HealthSample, User, as_utc


def user_tz(user: User) -> ZoneInfo:
    try:
        return ZoneInfo(user.timezone or "Europe/Zurich")
    except Exception:  # unbekannte Zeitzone -> Standard
        return ZoneInfo("Europe/Zurich")


def local_day(dt: datetime, tz: ZoneInfo) -> date:
    return as_utc(dt).astimezone(tz).date()


def _day_bounds(day: date, tz: ZoneInfo) -> datetime:
    return datetime.combine(day, time.min, tzinfo=tz).astimezone(UTC)


def _stats(rows: list[tuple[datetime, datetime, float | None, str | None, str | None, str]], cumulative: bool):
    values = [r[2] for r in rows if r[2] is not None]
    duration = sum(max((as_utc(r[1]) - as_utc(r[0])).total_seconds(), 0) for r in rows)
    primary = None
    if cumulative and values:
        by_src: dict[str, float] = defaultdict(float)
        watches = set()
        for _, _, v, name, dev, _origin in rows:
            if v is not None:
                by_src[name or "?"] += v
                if "watch" in f"{name} {dev}".lower():
                    watches.add(name or "?")
        watch = {k: v for k, v in by_src.items() if k in watches}
        pool = watch or by_src
        primary = max(pool, key=lambda k: pool[k])
        used = [r for r in rows if r[2] is not None and (r[3] or "?") == primary]
        values = [r[2] for r in used]
    # Alle Plattformen, die an diesem Tag Daten geliefert haben (auch wenn bei Summen nur eine Quelle zählt).
    origins = ",".join(union(r[5] for r in rows))
    if values:
        total = sum(values)
        return dict(count=len(rows), sum=total, min=min(values), max=max(values),
                    avg=total / len(values), duration_s=duration, primary_source=primary, origins=origins)
    return dict(count=len(rows), sum=None, min=None, max=None, avg=None, duration_s=duration,
                primary_source=None, origins=origins)


async def recompute_days(db: AsyncSession, user: User, data_type: str, days: set[date]) -> None:
    if not days:
        return
    spec = types_by_id().get(data_type, {})
    cumulative = spec.get("aggregation") == "sum"
    tz = user_tz(user)
    lo = _day_bounds(min(days), tz)
    hi = _day_bounds(max(days) + timedelta(days=1), tz)
    result = await db.execute(
        select(HealthSample.start_at, HealthSample.end_at, HealthSample.value,
               HealthSample.source_name, HealthSample.source_device, HealthSample.origin)
        .where(HealthSample.user_id == user.id, HealthSample.type == data_type,
               HealthSample.start_at >= lo, HealthSample.start_at < hi)
    )
    per_day: dict[date, list] = defaultdict(list)
    for row in result:
        d = local_day(row[0], tz)
        if d in days:
            per_day[d].append(tuple(row))
    await db.execute(
        delete(DailyAggregate).where(
            DailyAggregate.user_id == user.id, DailyAggregate.type == data_type, DailyAggregate.day.in_(days)
        )
    )
    for d, rows in per_day.items():
        db.add(DailyAggregate(user_id=user.id, type=data_type, day=d, scope=ALL, **_stats(rows, cumulative)))
        platforms = union(r[5] for r in rows)
        if len(platforms) > 1:  # für den Plattform-Schalter zusätzlich je Plattform rechnen
            for p in platforms:
                db.add(DailyAggregate(user_id=user.id, type=data_type, day=d, scope=p,
                                      **_stats([r for r in rows if r[5] == p], cumulative)))


async def rebuild_user(db: AsyncSession, user: User) -> int:
    """Berechnet alle Tagesaggregate eines Benutzers neu (reproduzierbar). Gibt die Zeilenzahl zurück."""
    await db.execute(delete(DailyAggregate).where(DailyAggregate.user_id == user.id))
    tz = user_tz(user)
    types = list(await db.scalars(select(HealthSample.type).where(HealthSample.user_id == user.id).distinct()))
    n = 0
    for t in types:
        starts = await db.scalars(select(HealthSample.start_at).where(HealthSample.user_id == user.id, HealthSample.type == t))
        days = {local_day(s, tz) for s in starts}
        await db.flush()
        await recompute_days(db, user, t, days)
        n += len(days)
    await db.flush()
    return n
