import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select

from health_api.db import session_maker
from health_api.models import HealthSample

from .helpers import bearer, login, make_user

STEPS = "HKQuantityTypeIdentifierStepCount"
HR = "HKQuantityTypeIdentifierHeartRate"
DEV = {"name": "iPhone", "platform": "ios", "model": "iPhone17,1"}


def sample(value=100.0, minutes=0, hk=None, **kw):
    start = datetime(2026, 1, 1, 8, 0, tzinfo=UTC) + timedelta(minutes=minutes)
    return {"hk_uuid": str(hk or uuid.uuid4()), "start": start.isoformat(),
            "end": (start + timedelta(minutes=5)).isoformat(), "value": value, "unit": "count",
            "source_name": "iPhone", **kw}


def batch(device_id, samples=(), deleted=(), data_type=STEPS, anchor=None, batch_id=None, history=False):
    return {"batch_id": str(batch_id or uuid.uuid4()), "device_id": device_id, "data_type": data_type,
            "samples": list(samples), "deleted_uuids": [str(d) for d in deleted],
            "anchor": anchor, "history_complete": history}


async def session(client, email="a@example.com"):
    await make_user(email)
    t = (await login(client, email, device=DEV)).json()
    return t, bearer(t), t["device_id"]


async def count_samples():
    async with session_maker()() as db:
        return await db.scalar(select(func.count()).select_from(HealthSample))


async def test_upload_and_status(client):
    t, h, dev = await session(client)
    r = await client.post("/api/v1/sync/batches", headers=h,
                          json=batch(dev, [sample(minutes=i) for i in range(3)], anchor="ANCHOR1", history=True))
    assert r.status_code == 200
    assert r.json() | {"batch_id": None} == {"batch_id": None, "duplicate": False, "received": 3, "inserted": 3, "deleted": 0}
    st = (await client.get("/api/v1/sync/status", headers=h)).json()
    assert st["total_samples"] == 3 and st["types_with_data"] == 1
    assert st["states"][0]["history_complete"] is True and st["states"][0]["sample_count"] == 3
    assert st["devices"][0]["name"] == "iPhone" and st["last_synced_at"]
    state = (await client.get(f"/api/v1/sync/state?device_id={dev}", headers=h)).json()
    assert state[0]["anchor"] == "ANCHOR1"


async def test_batch_is_idempotent(client):
    t, h, dev = await session(client)
    b = batch(dev, [sample()], anchor="A1")
    first = await client.post("/api/v1/sync/batches", headers=h, json=b)
    again = await client.post("/api/v1/sync/batches", headers=h, json=b)
    assert first.json()["duplicate"] is False and again.json()["duplicate"] is True
    assert again.json()["inserted"] == 1
    assert await count_samples() == 1
    st = (await client.get("/api/v1/sync/status", headers=h)).json()
    assert st["states"][0]["sample_count"] == 1  # nicht doppelt gezählt


async def test_same_sample_in_new_batch_is_deduplicated(client):
    t, h, dev = await session(client)
    s = sample()
    await client.post("/api/v1/sync/batches", headers=h, json=batch(dev, [s]))
    r = await client.post("/api/v1/sync/batches", headers=h, json=batch(dev, [s, sample(minutes=10)]))
    assert r.json()["inserted"] == 1 and await count_samples() == 2


async def test_duplicate_uuid_within_one_batch(client):
    t, h, dev = await session(client)
    s = sample()
    r = await client.post("/api/v1/sync/batches", headers=h, json=batch(dev, [s, s]))
    assert r.json()["inserted"] == 1 and await count_samples() == 1


async def test_deletions_remove_samples_and_block_late_reinsert(client):
    t, h, dev = await session(client)
    keep, drop = sample(minutes=0), sample(minutes=10)
    await client.post("/api/v1/sync/batches", headers=h, json=batch(dev, [keep, drop]))
    r = await client.post("/api/v1/sync/batches", headers=h, json=batch(dev, deleted=[drop["hk_uuid"]]))
    assert r.json()["deleted"] == 1 and await count_samples() == 1
    late = await client.post("/api/v1/sync/batches", headers=h, json=batch(dev, [drop]))
    assert late.json()["inserted"] == 0 and await count_samples() == 1


async def test_two_devices_same_user_share_samples_but_not_anchors(client):
    t1, h, dev1 = await session(client)
    dev2 = (await client.post("/api/v1/me/devices", headers=h, json={"name": "iPad", "platform": "ios"})).json()["id"]
    s = sample()
    await client.post("/api/v1/sync/batches", headers=h, json=batch(dev1, [s], anchor="A-dev1"))
    r = await client.post("/api/v1/sync/batches", headers=h, json=batch(dev2, [s, sample(minutes=7)], anchor="A-dev2"))
    assert r.json()["inserted"] == 1 and await count_samples() == 2
    s1 = (await client.get(f"/api/v1/sync/state?device_id={dev1}", headers=h)).json()[0]
    s2 = (await client.get(f"/api/v1/sync/state?device_id={dev2}", headers=h)).json()[0]
    assert (s1["anchor"], s2["anchor"]) == ("A-dev1", "A-dev2")
    st = (await client.get("/api/v1/sync/status", headers=h)).json()
    assert len(st["devices"]) == 2


async def test_users_are_isolated(client):
    ta, ha, deva = await session(client, "a@example.com")
    tb, hb, devb = await session(client, "b@example.com")
    s = sample()
    await client.post("/api/v1/sync/batches", headers=ha, json=batch(deva, [s]))
    # Benutzer B darf Gerät/Batch von A nicht verwenden
    assert (await client.post("/api/v1/sync/batches", headers=hb, json=batch(deva, [s]))).status_code == 404
    assert (await client.get(f"/api/v1/sync/state?device_id={deva}", headers=hb)).status_code == 404
    # Dasselbe HealthKit-UUID bei B ist ein eigenes Sample (Eindeutigkeit gilt pro Benutzer)
    r = await client.post("/api/v1/sync/batches", headers=hb, json=batch(devb, [s]))
    assert r.json()["inserted"] == 1 and await count_samples() == 2
    assert (await client.get("/api/v1/sync/status", headers=hb)).json()["total_samples"] == 1
    # B darf die Batch-ID von A nicht wiederverwenden
    bid = uuid.uuid4()
    await client.post("/api/v1/sync/batches", headers=ha, json=batch(deva, [sample()], batch_id=bid))
    assert (await client.post("/api/v1/sync/batches", headers=hb, json=batch(devb, [sample()], batch_id=bid))).status_code == 409


async def test_revoked_device_cannot_upload(client):
    t, h, dev = await session(client)
    other = (await login(client)).json()
    await client.delete(f"/api/v1/me/devices/{dev}", headers=bearer(other))
    r = await client.post("/api/v1/sync/batches", headers=bearer(other), json=batch(dev, [sample()]))
    assert r.status_code == 403


async def test_unsupported_and_local_only_types_rejected(client):
    t, h, dev = await session(client)
    for dt in ("HKQuantityTypeIdentifierDoesNotExist", "HKClinicalTypeIdentifierLabResultRecord", "HKWorkoutType"):
        r = await client.post("/api/v1/sync/batches", headers=h, json=batch(dev, [sample()], data_type=dt))
        assert r.status_code == 422, dt


async def test_validation(client):
    t, h, dev = await session(client)
    bad = sample()
    bad["end"] = "2025-12-31T00:00:00+00:00"
    assert (await client.post("/api/v1/sync/batches", headers=h, json=batch(dev, [bad]))).status_code == 422
    assert (await client.post("/api/v1/sync/batches", json=batch(dev, [sample()]))).status_code == 401


async def test_category_sample_and_metadata(client):
    t, h, dev = await session(client)
    s = sample(value=None, unit=None, category_value=4, metadata={"HKTimeZone": "Europe/Zurich", "n": 2})
    r = await client.post("/api/v1/sync/batches", headers=h,
                          json=batch(dev, [s], data_type="HKCategoryTypeIdentifierSleepAnalysis"))
    assert r.status_code == 200
    async with session_maker()() as db:
        row = await db.scalar(select(HealthSample))
    assert row.category_value == 4 and row.sample_metadata["HKTimeZone"] == "Europe/Zurich"


async def test_error_report_and_status(client):
    t, h, dev = await session(client)
    r = await client.post("/api/v1/sync/errors", headers=h,
                          json={"device_id": dev, "data_type": HR, "message": "Netzwerk nicht erreichbar"})
    assert r.status_code == 201
    st = (await client.get("/api/v1/sync/status", headers=h)).json()
    assert st["last_error"]["message"] == "Netzwerk nicht erreichbar"


async def test_catalog_available(client):
    t, h, dev = await session(client)
    cat = (await client.get("/api/v1/sync/catalog", headers=h)).json()
    ids = {x["id"] for x in cat["types"]}
    assert STEPS in ids and "HKCategoryTypeIdentifierSleepAnalysis" in ids and cat["version"] >= 1
    assert len(ids) == len(cat["types"])
    assert all(x["sync"] in ("sync", "adapter", "local_only", "unsupported") for x in cat["types"])
    clinical = [x for x in cat["types"] if x["kind"] == "clinical"]
    assert clinical and all(x["sync"] == "local_only" for x in clinical)


async def test_user_deletion_cascades(client):
    t, h, dev = await session(client)
    await client.post("/api/v1/sync/batches", headers=h, json=batch(dev, [sample()]))
    from health_api.models import User
    async with session_maker()() as db:
        u = await db.scalar(select(User))
        await db.delete(u)
        await db.commit()
    assert await count_samples() == 0


def test_catalog_copies_are_current():
    """packages/health-catalog ist die Quelle; die Kopie im API-Paket muss identisch sein."""
    import pathlib
    here = pathlib.Path(__file__).resolve()
    src = here.parents[3] / "packages/health-catalog/catalog.json"
    for copy in (here.parents[1] / "health_api/data/catalog.json",
                 here.parents[3] / "apps/android/app/src/main/assets/catalog.json",
                 here.parents[3] / "apps/ios/HealthSyncKit/Sources/HealthSyncKit/Resources/catalog.json"):
        assert src.read_text() == copy.read_text(), "python3 packages/health-catalog/generate.py ausführen"
