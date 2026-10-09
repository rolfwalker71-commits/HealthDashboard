import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from health_api.db import session_maker
from health_api.models import Family, FamilyMember, User

from .helpers import bearer, login, make_user

STEPS = "HKQuantityTypeIdentifierStepCount"
HR = "HKQuantityTypeIdentifierHeartRate"
SLEEP = "HKCategoryTypeIdentifierSleepAnalysis"
T0 = datetime(2026, 5, 1, 7, 0, tzinfo=UTC)
DEV = {"name": "iPhone", "platform": "ios"}


async def family(*users: User, name="Familie"):
    async with session_maker()() as db:
        f = Family(name=name)
        db.add(f)
        await db.flush()
        for u in users:
            db.add(FamilyMember(family_id=f.id, user_id=u.id))
        await db.commit()
        return f.id


async def person(client, email, role="member"):
    u = await make_user(email, role=role)
    t = (await login(client, email, device=DEV)).json()
    return u, bearer(t), t["device_id"]


async def put_samples(client, h, dev, type_, n=3, value=100.0, **extra):
    samples = [{"hk_uuid": str(uuid.uuid4()), "start": (T0 + timedelta(days=i)).isoformat(), "end": (T0 + timedelta(days=i, minutes=5)).isoformat(),
                "value": value, "unit": "count", "source_name": "Watch", **extra} for i in range(n)]
    r = await client.post("/api/v1/sync/batches", headers=h, json={"batch_id": str(uuid.uuid4()), "device_id": dev, "data_type": type_,
                          "samples": samples, "anchor": None, "history_complete": False})
    assert r.status_code == 200, r.text


async def put_workout_with_route(client, h, dev):
    hk = str(uuid.uuid4())
    w = {"hk_uuid": hk, "activity_type": 37, "activity_name": "running", "start": T0.isoformat(), "end": (T0 + timedelta(minutes=10)).isoformat(),
         "duration_s": 600, "distance_m": 2000, "statistics": []}
    await client.post("/api/v1/sync/workouts", headers=h, json={"batch_id": str(uuid.uuid4()), "device_id": dev, "workouts": [w], "deleted_uuids": [], "anchor": "a", "history_complete": True})
    pts = [{"t": (T0 + timedelta(seconds=i * 30)).isoformat(), "lat": 47 + i * 0.0009, "lon": 8} for i in range(20)]
    await client.post(f"/api/v1/sync/workouts/{hk}/route", headers=h, json={"device_id": dev, "offset": 0, "points": pts})
    return (await client.get("/api/v1/workouts", headers=h)).json()[0]["id"]


async def setup_pair(client):
    owner, ho, dev = await person(client, "owner@example.com")
    viewer, hv, _ = await person(client, "viewer@example.com")
    await family(owner, viewer)
    return owner, ho, dev, viewer, hv


async def test_default_is_private_even_inside_family(client):
    owner, ho, dev, viewer, hv = await setup_pair(client)
    await put_samples(client, ho, dev, STEPS)
    r = await client.get(f"/api/v1/data/types?owner={owner.id}", headers=hv)
    assert r.status_code == 403
    assert (await client.get("/api/v1/data/types", headers=hv)).json() == []  # eigene Daten bleiben leer
    assert (await client.get("/api/v1/sharing/shared-with-me", headers=hv)).json() == []


async def test_grant_is_granular_and_revocable(client):
    owner, ho, dev, viewer, hv = await setup_pair(client)
    await put_samples(client, ho, dev, STEPS)
    await put_samples(client, ho, dev, HR, unit="count/min")
    g = await client.put(f"/api/v1/sharing/grants/{viewer.id}", headers=ho, json={"categories": ["activity"]})
    assert g.status_code == 200 and g.json()["categories"] == ["activity"]
    types = (await client.get(f"/api/v1/data/types?owner={owner.id}", headers=hv)).json()
    assert [t["type"] for t in types] == [STEPS]  # Puls (Gruppe heart) ist nicht freigegeben und fehlt in der Liste
    ok = await client.get(f"/api/v1/data/series?type={STEPS}&owner={owner.id}", headers=hv)
    assert ok.status_code == 200 and len(ok.json()["points"]) == 3
    assert (await client.get(f"/api/v1/data/series?type={HR}&owner={owner.id}", headers=hv)).status_code == 403
    assert (await client.get(f"/api/v1/data/latest?types={STEPS},{HR}&owner={owner.id}", headers=hv)).status_code == 403
    assert (await client.get(f"/api/v1/analysis/series?types={STEPS},{HR}&owner={owner.id}", headers=hv)).status_code == 403
    assert (await client.get(f"/api/v1/analysis/stats?type={HR}&owner={owner.id}", headers=hv)).status_code == 403
    assert (await client.get(f"/api/v1/analysis/correlation?a={STEPS}&b={HR}&owner={owner.id}", headers=hv)).status_code == 403
    sw = (await client.get("/api/v1/sharing/shared-with-me", headers=hv)).json()
    assert sw[0]["owner"]["display_name"] == "owner" and sw[0]["categories"] == ["activity"]
    # Kategorie ergänzen, dann alles widerrufen
    await client.put(f"/api/v1/sharing/grants/{viewer.id}", headers=ho, json={"categories": ["activity", "heart"]})
    assert (await client.get(f"/api/v1/data/series?type={HR}&owner={owner.id}", headers=hv)).status_code == 200
    assert (await client.delete(f"/api/v1/sharing/grants/{viewer.id}", headers=ho)).status_code == 204
    assert (await client.get(f"/api/v1/data/series?type={STEPS}&owner={owner.id}", headers=hv)).status_code == 403
    assert (await client.get("/api/v1/sharing/grants", headers=ho)).json() == []
    # erneute Freigabe funktioniert
    await client.put(f"/api/v1/sharing/grants/{viewer.id}", headers=ho, json={"categories": ["activity"]})
    assert (await client.get(f"/api/v1/data/series?type={STEPS}&owner={owner.id}", headers=hv)).status_code == 200


async def test_only_within_same_family(client):
    owner, ho, dev = await person(client, "owner@example.com")
    stranger, hs, _ = await person(client, "stranger@example.com")
    await family(owner, name="A")
    await family(stranger, name="B")
    r = await client.put(f"/api/v1/sharing/grants/{stranger.id}", headers=ho, json={"categories": ["activity"]})
    assert r.status_code == 403
    assert (await client.get(f"/api/v1/data/types?owner={owner.id}", headers=hs)).status_code == 403
    assert (await client.get("/api/v1/sharing/family-members", headers=ho)).json() == []


async def test_leaving_family_ends_access(client):
    owner, ho, dev, viewer, hv = await setup_pair(client)
    await put_samples(client, ho, dev, STEPS)
    await client.put(f"/api/v1/sharing/grants/{viewer.id}", headers=ho, json={"categories": ["activity"]})
    assert (await client.get(f"/api/v1/data/series?type={STEPS}&owner={owner.id}", headers=hv)).status_code == 200
    async with session_maker()() as db:
        for m in await db.scalars(select(FamilyMember).where(FamilyMember.user_id == viewer.id)):
            await db.delete(m)
        await db.commit()
    assert (await client.get(f"/api/v1/data/series?type={STEPS}&owner={owner.id}", headers=hv)).status_code == 403
    assert (await client.get("/api/v1/sharing/shared-with-me", headers=hv)).json() == []


async def test_admin_has_no_automatic_access(client):
    owner, ho, dev = await person(client, "owner@example.com")
    admin, ha, _ = await person(client, "admin@example.com", role="admin")
    await family(owner, admin)
    await put_samples(client, ho, dev, STEPS)
    assert (await client.get(f"/api/v1/data/types?owner={owner.id}", headers=ha)).status_code == 403
    assert (await client.get(f"/api/v1/data/series?type={STEPS}&owner={owner.id}", headers=ha)).status_code == 403


async def test_unknown_owner_and_self_owner(client):
    owner, ho, dev, viewer, hv = await setup_pair(client)
    await put_samples(client, ho, dev, STEPS)
    assert (await client.get(f"/api/v1/data/types?owner={uuid.uuid4()}", headers=hv)).status_code == 403  # gleiche Antwort wie «nicht freigegeben»
    assert len((await client.get(f"/api/v1/data/types?owner={owner.id}", headers=ho)).json()) == 1  # eigene ID ist erlaubt


async def test_gps_route_is_a_separate_category(client):
    owner, ho, dev, viewer, hv = await setup_pair(client)
    wid = await put_workout_with_route(client, ho, dev)
    await client.put(f"/api/v1/sharing/grants/{viewer.id}", headers=ho, json={"categories": ["workout"]})
    assert len((await client.get(f"/api/v1/workouts?owner={owner.id}", headers=hv)).json()) == 1
    assert (await client.get(f"/api/v1/workouts/{wid}?owner={owner.id}", headers=hv)).status_code == 200
    assert (await client.get(f"/api/v1/workouts/{wid}/route?owner={owner.id}", headers=hv)).status_code == 403  # Workout-Freigabe enthält keine Route
    assert (await client.get(f"/api/v1/workouts/summary?owner={owner.id}", headers=hv)).status_code == 200
    await client.put(f"/api/v1/sharing/grants/{viewer.id}", headers=ho, json={"categories": ["workout", "gps"]})
    r = await client.get(f"/api/v1/workouts/{wid}/route?owner={owner.id}", headers=hv)
    assert r.status_code == 200 and r.json()["distance_m"] > 0
    # Ohne Workout-Freigabe (nur GPS) gibt es auch keine Route
    await client.put(f"/api/v1/sharing/grants/{viewer.id}", headers=ho, json={"categories": ["gps"]})
    assert (await client.get(f"/api/v1/workouts/{wid}/route?owner={owner.id}", headers=hv)).status_code == 403


async def test_workout_ids_of_other_people_never_resolve(client):
    owner, ho, dev, viewer, hv = await setup_pair(client)
    wid = await put_workout_with_route(client, ho, dev)
    await client.put(f"/api/v1/sharing/grants/{viewer.id}", headers=ho, json={"categories": ["workout", "gps"]})
    # Das eigene Konto des Betrachters darf das Workout des Besitzers NICHT ohne owner-Parameter öffnen
    assert (await client.get(f"/api/v1/workouts/{wid}", headers=hv)).status_code == 404
    # Vergleich über den Besitzer verlangt zwei Workouts des Besitzers
    assert (await client.get(f"/api/v1/workouts/compare?ids={wid},{uuid.uuid4()}&owner={owner.id}", headers=hv)).status_code == 404


async def test_sleep_and_rings_and_virtual_series(client):
    owner, ho, dev, viewer, hv = await setup_pair(client)
    night = [{"hk_uuid": str(uuid.uuid4()), "start": (T0 - timedelta(hours=8)).isoformat(), "end": T0.isoformat(), "category_value": 1, "source_name": "Watch"}]
    await client.post("/api/v1/sync/batches", headers=ho, json={"batch_id": str(uuid.uuid4()), "device_id": dev, "data_type": SLEEP, "samples": night, "anchor": None, "history_complete": False})
    await client.post("/api/v1/sync/activity-summaries", headers=ho, json={"batch_id": str(uuid.uuid4()), "device_id": dev, "anchor": "x", "history_complete": True,
                      "summaries": [{"day": "2026-05-01", "active_energy_kcal": 400, "active_energy_goal": 500}]})
    q = "from=2026-04-25&to=2026-05-10"
    assert (await client.get(f"/api/v1/sleep/nights?{q}&owner={owner.id}", headers=hv)).status_code == 403
    await client.put(f"/api/v1/sharing/grants/{viewer.id}", headers=ho, json={"categories": ["sleep"]})
    r = await client.get(f"/api/v1/sleep/nights?{q}&owner={owner.id}", headers=hv)
    assert r.status_code == 200 and r.json()["summary"]["nights"] == 1
    assert (await client.get(f"/api/v1/activity/rings?{q}&owner={owner.id}", headers=hv)).status_code == 403
    assert (await client.get(f"/api/v1/analysis/series?types=virtual:sleep_asleep_h&{q}&owner={owner.id}", headers=hv)).status_code == 200
    assert (await client.get(f"/api/v1/analysis/series?types=virtual:workout_count&{q}&owner={owner.id}", headers=hv)).status_code == 403
    await client.put(f"/api/v1/sharing/grants/{viewer.id}", headers=ho, json={"categories": ["activity"]})
    assert (await client.get(f"/api/v1/activity/rings?{q}&owner={owner.id}", headers=hv)).json()[0]["active_energy_kcal"] == 400


async def test_sensitive_categories_only_when_explicitly_granted(client):
    owner, ho, dev, viewer, hv = await setup_pair(client)
    await put_samples(client, ho, dev, "HKCategoryTypeIdentifierHeadache", n=1, value=None, category_value=1, unit=None)
    await client.put(f"/api/v1/sharing/grants/{viewer.id}", headers=ho, json={"categories": ["activity", "heart", "sleep", "body"]})
    assert (await client.get(f"/api/v1/data/types?owner={owner.id}", headers=hv)).json() == []  # Symptome sind nicht dabei
    assert (await client.get(f"/api/v1/data/series?type=HKCategoryTypeIdentifierHeadache&owner={owner.id}", headers=hv)).status_code == 403
    cats = {c["id"]: c["sensitive"] for c in (await client.get("/api/v1/sharing/categories", headers=ho)).json()}
    assert cats["symptoms"] and cats["reproductive"] and cats["gps"] and not cats["activity"]
    assert "clinical" not in cats and "profile" not in cats


async def test_validation_and_membership_rules(client):
    owner, ho, dev, viewer, hv = await setup_pair(client)
    assert (await client.put(f"/api/v1/sharing/grants/{viewer.id}", headers=ho, json={"categories": ["kaffee"]})).status_code == 422
    assert (await client.put(f"/api/v1/sharing/grants/{owner.id}", headers=ho, json={"categories": ["activity"]})).status_code == 422
    assert (await client.put(f"/api/v1/sharing/grants/{uuid.uuid4()}", headers=ho, json={"categories": ["activity"]})).status_code == 403
    assert (await client.get("/api/v1/sharing/grants")).status_code == 401
    members = (await client.get("/api/v1/sharing/family-members", headers=ho)).json()
    assert [m["display_name"] for m in members] == ["viewer"]


async def test_deactivated_owner_and_deletion_cascade(client):
    owner, ho, dev, viewer, hv = await setup_pair(client)
    await put_samples(client, ho, dev, STEPS)
    await client.put(f"/api/v1/sharing/grants/{viewer.id}", headers=ho, json={"categories": ["activity"]})
    async with session_maker()() as db:
        u = await db.get(User, owner.id)
        u.is_active = False
        await db.commit()
    assert (await client.get(f"/api/v1/data/types?owner={owner.id}", headers=hv)).status_code == 403
    async with session_maker()() as db:
        await db.delete(await db.get(User, owner.id))
        await db.commit()
        from health_api.models_share import SharingGrant
        assert (await db.scalars(select(SharingGrant))).all() == []
