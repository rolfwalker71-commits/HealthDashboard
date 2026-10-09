"""Synthetische Daten und Hilfen für die Tests zu Berichten, Benachrichtigungen und Zielen."""
import re
import uuid
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from health_api.db import session_maker
from health_api.models import (
    ActivitySummary, DailyAggregate, Device, HealthSample, SyncState, User, Workout,
)

from .helpers import bearer, login, make_user

Q = "HKQuantityTypeIdentifier"
STEPS, RHR, HRV, WEIGHT = f"{Q}StepCount", f"{Q}RestingHeartRate", f"{Q}HeartRateVariabilitySDNN", f"{Q}BodyMass"
ZH = ZoneInfo("Europe/Zurich")


async def user_headers(client, email="a@example.com", role="member", locale=None, timezone=None):
    u = await make_user(email, role=role)
    if locale or timezone:
        async with session_maker()() as db:
            row = await db.get(User, u.id)
            row.locale = locale or row.locale
            row.timezone = timezone or row.timezone
            await db.commit()
    t = (await login(client, email)).json()
    return u, bearer(t)


async def load_user(uid) -> User:
    async with session_maker()() as db:
        return await db.get(User, uid)


async def seed_daily(user_id, type_: str, values: dict[date, float]) -> None:
    async with session_maker()() as db:
        for d, v in values.items():
            db.add(DailyAggregate(user_id=user_id, type=type_, day=d, count=1, sum=v, min=v, max=v, avg=v, duration_s=0))
        await db.commit()


async def seed_sleep(user_id, nights: dict[date, float]) -> None:
    """Je Aufwachtag eine Nacht mit `h` Stunden Kernschlaf, endend 07:00 Ortszeit."""
    async with session_maker()() as db:
        for d, h in nights.items():
            end = datetime.combine(d, time(7, 0), tzinfo=ZH)
            db.add(HealthSample(user_id=user_id, hk_uuid=uuid.uuid4(), type=f"{Q.replace('Quantity', 'Category')}SleepAnalysis",
                                start_at=(end - timedelta(hours=h)).astimezone(UTC), end_at=end.astimezone(UTC),
                                category_value=3, source_name="Apple Watch"))
        await db.commit()


async def seed_workouts(user_id, items: list[tuple[date, str, float, float, float]]) -> None:
    """(Tag, Sportart, km, Minuten, kcal)"""
    async with session_maker()() as db:
        for d, name, km, minutes, kcal in items:
            start = datetime.combine(d, time(7, 0), tzinfo=ZH).astimezone(UTC)
            db.add(Workout(user_id=user_id, hk_uuid=uuid.uuid4(), activity_type=37, activity_name=name, start_at=start,
                           end_at=start + timedelta(minutes=minutes), duration_s=minutes * 60, distance_m=km * 1000,
                           energy_kcal=kcal, has_route=True))
        await db.commit()


async def seed_rings(user_id, rows: list[tuple[date, float, float, float]]) -> None:
    """(Tag, kcal, Minuten, Stunden) gegen die Ziele 500 / 30 / 12"""
    async with session_maker()() as db:
        for d, kcal, ex, st in rows:
            db.add(ActivitySummary(user_id=user_id, day=d, active_energy_kcal=kcal, active_energy_goal=500, exercise_min=ex,
                                   exercise_goal=30, stand_hours=st, stand_goal=12))
        await db.commit()


async def seed_sync(user_id, last: datetime | None, revoked: bool = False) -> uuid.UUID:
    async with session_maker()() as db:
        dev = Device(user_id=user_id, name="iPhone", platform="ios", revoked_at=datetime.now(UTC) if revoked else None)
        db.add(dev)
        await db.flush()
        db.add(SyncState(user_id=user_id, device_id=dev.id, data_type=STEPS, last_synced_at=last))
        await db.commit()
        return dev.id


def pdf_text(data: bytes) -> str:
    """Einfache Textextraktion aus unkomprimierten reportlab-Inhaltsströmen (WinAnsi, Oktal-Escapes)."""
    out = []
    for m in re.finditer(rb"\(((?:\\.|[^\\)])*)\) Tj", data):
        raw = re.sub(rb"\\([0-7]{3}|.)", lambda x: bytes([int(x.group(1), 8)]) if len(x.group(1)) == 3 else x.group(1), m.group(1))
        out.append(raw.decode("cp1252"))
    return "\n".join(out)


def pdf_pages(data: bytes) -> int:
    return len(re.findall(rb"/Type /Page\b(?!s)", data))
