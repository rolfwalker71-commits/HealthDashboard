from collections import defaultdict
from datetime import date, timedelta

from .models import DailyAggregate
from .schemas import SeriesPoint

BUCKETS = ("day", "week", "month", "year")


def bucket_start(d: date, bucket: str) -> date:
    if bucket == "week":
        return d - timedelta(days=d.weekday())  # Montag
    if bucket == "month":
        return d.replace(day=1)
    if bucket == "year":
        return d.replace(month=1, day=1)
    return d


def bucket_rows(rows: list[DailyAggregate], bucket: str) -> list[SeriesPoint]:
    """Fasst Tagesaggregate zu Intervallen zusammen. Intervalle ohne Daten fehlen (keine Nullwerte)."""
    groups: dict[date, list[DailyAggregate]] = defaultdict(list)
    for r in rows:
        groups[bucket_start(r.day, bucket)].append(r)
    points = []
    for b in sorted(groups):
        g = groups[b]
        vals = [r for r in g if r.sum is not None]
        n_values = sum(r.count for r in vals)
        total = sum(r.sum for r in vals) if vals else None
        avg = sum(r.avg * r.count for r in vals if r.avg is not None) / n_values if vals and n_values else None
        dur = [r.duration_s for r in g if r.duration_s is not None]
        points.append(SeriesPoint(
            bucket=b, count=sum(r.count for r in g), days=len(g), sum=total,
            min=min((r.min for r in vals if r.min is not None), default=None),
            max=max((r.max for r in vals if r.max is not None), default=None),
            avg=avg, duration_s=sum(dur) if dur else None,
        ))
    return points
