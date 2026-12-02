from datetime import UTC, date, datetime, time, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..aggregate import user_tz
from ..db import get_session
from ..deps import current_user  # noqa: F401
from ..sharing import Scope, data_scope
from ..models import HealthSample, User, as_utc
from ..sleep import Iv, analyze_nights, regularity

router = APIRouter(prefix="/sleep", tags=["sleep"])
SLEEP = "HKCategoryTypeIdentifierSleepAnalysis"
Q = "HKQuantityTypeIdentifier"


async def load_nights(db: AsyncSession, user: User, start: date, end: date) -> list[dict]:
    """Nächte, deren Aufwachtag in [start, end] liegt. Schlafdaten reichen in den Vortag zurück."""
    tz = user_tz(user)
    lo = datetime.combine(start - timedelta(days=2), time.min, tzinfo=tz).astimezone(UTC)
    hi = datetime.combine(end + timedelta(days=2), time.min, tzinfo=tz).astimezone(UTC)
    rows = await db.execute(
        select(HealthSample.start_at, HealthSample.end_at, HealthSample.category_value, HealthSample.source_name,
               HealthSample.origin).where(
            HealthSample.user_id == user.id, HealthSample.type == SLEEP,
            HealthSample.category_value.is_not(None), HealthSample.end_at > lo, HealthSample.start_at < hi,
        )
    )
    ivs = [Iv(as_utc(a), as_utc(b), int(v), s or "?", o) for a, b, v, s, o in rows if 0 <= int(v) <= 5]
    return [n for n in analyze_nights(ivs, tz) if start <= n["date"] <= end]


async def _vitals(db: AsyncSession, user: User, n: dict) -> dict:
    a, b = n.get("sleep_start"), n.get("wake")
    out = dict(avg_hr=None, min_hr=None, resp_rate=None, wrist_temp=None)
    if not (a and b):
        return out
    for key, typ in (("avg_hr", f"{Q}HeartRate"), ("resp_rate", f"{Q}RespiratoryRate"), ("wrist_temp", f"{Q}AppleSleepingWristTemperature")):
        vals = list(await db.scalars(select(HealthSample.value).where(
            HealthSample.user_id == user.id, HealthSample.type == typ, HealthSample.value.is_not(None),
            HealthSample.start_at >= a, HealthSample.start_at <= b)))
        if vals:
            out[key] = sum(vals) / len(vals)
            if key == "avg_hr":
                out["min_hr"] = min(vals)
    return out


def _brief(n: dict, vitals: dict | None = None, with_segments: bool = False) -> dict:
    keys = ("date", "source", "origins", "bed_start", "bed_end", "sleep_start", "wake", "in_bed_s", "asleep_s", "awake_s", "core_s",
            "deep_s", "rem_s", "unspecified_s", "efficiency", "nap_s")
    d = {k: n.get(k) for k in keys}
    if vitals:
        d.update(vitals)
    if with_segments:
        d["segments"] = n["segments"]
    return d


@router.get("/nights")
async def nights(start: date = Query(alias="from"), end: date = Query(alias="to"),
                 scope: Scope = Depends(data_scope), db: AsyncSession = Depends(get_session)):
    scope.require("sleep")
    user = scope.user
    if (end - start).days > 400:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Zeitraum zu gross (max. 400 Tage).")
    ns = await load_nights(db, user, start, end)
    tz = user_tz(user)
    asleep = [n["asleep_s"] for n in ns if n["asleep_s"] > 0]
    return dict(
        nights=[_brief(n) for n in ns],
        summary=dict(nights=len(ns), avg_asleep_s=sum(asleep) / len(asleep) if asleep else None,
                     avg_efficiency=(lambda e: sum(e) / len(e) if e else None)([n["efficiency"] for n in ns if n["efficiency"]])),
        regularity=regularity(ns, tz),
    )


@router.get("/nights/{day}")
async def night_detail(day: date, scope: Scope = Depends(data_scope), db: AsyncSession = Depends(get_session)):
    scope.require("sleep")
    user = scope.user
    ns = await load_nights(db, user, day, day)
    if not ns:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Keine Schlafdaten für diesen Tag.")
    n = ns[0]
    return _brief(n, await _vitals(db, user, n), with_segments=True)
