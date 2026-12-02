"""Herkunft Apple Health / Health Connect, Aktualisieren und Löschen über die Record-ID, doppelte Trainings."""
import uuid
from datetime import UTC, datetime, timedelta

from .helpers import bearer, login, make_user

STEPS = "HKQuantityTypeIdentifierStepCount"
T0 = datetime(2026, 5, 4, 8, tzinfo=UTC)
DAY = {"from": "2026-05-04", "to": "2026-05-04"}


async def _device(client, platform):
    tok = (await login(client, device={"name": platform, "platform": platform})).json()
    return bearer(tok), tok["device_id"]


def _sample(value, source, record=None, device=None, offset=0, key=None):
    return {"hk_uuid": str(uuid.uuid5(uuid.NAMESPACE_URL, key or f"{record or uuid.uuid4()}#{offset}")),
            "start": (T0 + timedelta(minutes=offset)).isoformat(), "end": (T0 + timedelta(minutes=offset + 5)).isoformat(),
            "value": value, "unit": "count", "source_name": source, "source_device": device, "source_record_id": record}


async def _upload(client, head, dev, samples=(), **extra):
    r = await client.post("/api/v1/sync/batches", headers=head, json={
        "batch_id": str(uuid.uuid4()), "device_id": dev, "data_type": STEPS, "samples": list(samples), **extra})
    assert r.status_code == 200, r.text
    return r.json()


async def _series(client, head):
    return (await client.get("/api/v1/data/series", headers=head, params={"type": STEPS, **DAY})).json()


async def test_origin_follows_device_platform(client):
    await make_user()
    ios, ios_dev = await _device(client, "ios")
    droid, droid_dev = await _device(client, "android")
    await _upload(client, ios, ios_dev, [_sample(100, "Apple Watch")])
    assert (await _series(client, ios))["origins"] == ["apple_health"]

    # Zweite Plattform: Die Summe nimmt EINE Quelle (Uhr am Gerätetyp erkannt), die Herkunft nennt beide Lieferanten.
    await _upload(client, droid, droid_dev, [_sample(500, "Fitbit", record="r1", device="Watch Pixel Watch", offset=10)])
    s = await _series(client, ios)
    assert s["points"][0]["sum"] == 500 and s["origins"] == ["apple_health", "health_connect"]
    types = (await client.get("/api/v1/data/types", headers=ios)).json()
    assert types[0]["origins"] == ["apple_health", "health_connect"]
    status = (await client.get("/api/v1/sync/status", headers=ios)).json()
    assert {d["platform"] for d in status["devices"]} == {"ios", "android"}


async def test_health_connect_record_update_and_delete(client):
    await make_user()
    head, dev = await _device(client, "android")
    await _upload(client, head, dev, [_sample(10, "Fit", "a", offset=0), _sample(20, "Fit", "a", offset=1)])
    assert (await _series(client, head))["points"][0]["sum"] == 30

    # Geänderter Record: gleiche abgeleitete UUID, neuer Wert, ein Teil entfällt.
    out = await _upload(client, head, dev, [_sample(70, "Fit", "a", offset=0)], replaced_record_ids=["a"])
    assert out["inserted"] == 1
    assert (await _series(client, head))["points"][0]["sum"] == 70

    out = await _upload(client, head, dev, deleted_record_ids=["a"])
    assert out["deleted"] == 1
    assert (await _series(client, head))["points"] == []


async def _workout(client, head, dev, minutes=0, record=None, **extra):
    r = await client.post("/api/v1/sync/workouts", headers=head, json={
        "batch_id": str(uuid.uuid4()), "device_id": dev, "workouts": [{
            "hk_uuid": str(uuid.uuid4()), "activity_type": 37, "activity_name": "running",
            "start": (T0 + timedelta(minutes=minutes)).isoformat(), "end": (T0 + timedelta(minutes=minutes + 30)).isoformat(),
            "duration_s": 1800, "distance_m": 5000, "source_record_id": record, **extra}]})
    assert r.status_code == 200, r.text


async def test_same_workout_from_both_platforms_counts_once(client):
    await make_user()
    ios, ios_dev = await _device(client, "ios")
    droid, droid_dev = await _device(client, "android")
    await _workout(client, ios, ios_dev, avg_hr=150)
    await _workout(client, droid, droid_dev, minutes=2, record="w1")
    await _workout(client, droid, droid_dev, minutes=300, record="w2")

    rows = (await client.get("/api/v1/workouts", headers=ios)).json()
    assert [r["origins"] for r in rows] == [["health_connect"], ["apple_health", "health_connect"]]
    detail = (await client.get(f"/api/v1/workouts/{rows[1]['id']}", headers=ios)).json()
    assert detail["origins"] == ["apple_health", "health_connect"]
    summary = (await client.get("/api/v1/workouts/summary", headers=ios, params={"group": "none"})).json()
    assert summary["totals"][0]["count"] == 2

    r = await client.post("/api/v1/sync/workouts", headers=droid, json={
        "batch_id": str(uuid.uuid4()), "device_id": droid_dev, "deleted_record_ids": ["w2"]})
    assert r.json()["deleted"] == 1
