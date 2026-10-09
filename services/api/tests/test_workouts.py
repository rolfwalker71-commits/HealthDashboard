import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select

from health_api.db import session_maker
from health_api.models import RoutePoint

from .helpers import bearer, login, make_user

HR = "HKQuantityTypeIdentifierHeartRate"
DEV = {"name": "iPhone", "platform": "ios"}
T0 = datetime(2026, 5, 1, 7, 0, tzinfo=UTC)


async def setup(client, email="a@example.com"):
    await make_user(email)
    t = (await login(client, email, device=DEV)).json()
    return bearer(t), t["device_id"]


def workout(minutes=45, km=10.0, name="running", start=T0, hk=None, **kw):
    return {"hk_uuid": str(hk or uuid.uuid4()), "activity_type": 37, "activity_name": name, "start": start.isoformat(),
            "end": (start + timedelta(minutes=minutes)).isoformat(), "duration_s": minutes * 60, "distance_m": km * 1000,
            "energy_kcal": 600, "elevation_gain_m": 80, "source_name": "Apple Watch", "statistics": [
                {"type": HR, "avg": 150, "min": 100, "max": 180, "unit": "count/min"}], **kw}


async def put_workouts(client, h, dev, ws, deleted=()):
    r = await client.post("/api/v1/sync/workouts", headers=h, json={
        "batch_id": str(uuid.uuid4()), "device_id": dev, "workouts": ws, "deleted_uuids": [str(d) for d in deleted],
        "anchor": "A", "history_complete": True})
    assert r.status_code == 200, r.text
    return r.json()


def route_points(n=26, start=T0):
    deg = 100 / 111_195
    return [{"t": (start + timedelta(seconds=i * 30)).isoformat(), "lat": 47 + i * deg, "lon": 8, "alt": 400 + i, "h_acc": 5}
            for i in range(n)]


async def upload_route(client, h, dev, hk, pts, offset=0):
    r = await client.post(f"/api/v1/sync/workouts/{hk}/route", headers=h, json={"device_id": dev, "offset": offset, "points": pts})
    assert r.status_code == 200, r.text
    return r.json()


async def test_workout_upload_dedup_and_list(client):
    h, dev = await setup(client)
    w = workout()
    r1 = await put_workouts(client, h, dev, [w])
    r2 = await put_workouts(client, h, dev, [w, workout(60, 25, "cycling", T0 + timedelta(days=1))])
    assert r1["inserted"] == 1 and r2["inserted"] == 1
    lst = (await client.get("/api/v1/workouts", headers=h)).json()
    assert [x["activity_name"] for x in lst] == ["cycling", "running"]  # neueste zuerst
    assert (await client.get("/api/v1/workouts?activity=running", headers=h)).json()[0]["distance_m"] == 10000
    assert len((await client.get("/api/v1/workouts?min_distance_km=20", headers=h)).json()) == 1
    assert len((await client.get("/api/v1/workouts?from=2026-05-02&to=2026-05-02", headers=h)).json()) == 1
    st = (await client.get("/api/v1/sync/status", headers=h)).json()
    assert st["states"][0]["data_type"] == "HKWorkoutType" and st["states"][0]["sample_count"] == 2


async def test_workout_batch_idempotent_and_deletion(client):
    h, dev = await setup(client)
    w = workout()
    body = {"batch_id": str(uuid.uuid4()), "device_id": dev, "workouts": [w], "deleted_uuids": [], "anchor": "A", "history_complete": False}
    assert (await client.post("/api/v1/sync/workouts", headers=h, json=body)).json()["duplicate"] is False
    assert (await client.post("/api/v1/sync/workouts", headers=h, json=body)).json()["duplicate"] is True
    assert len((await client.get("/api/v1/workouts", headers=h)).json()) == 1
    r = await put_workouts(client, h, dev, [], deleted=[w["hk_uuid"]])
    assert r["deleted"] == 1 and (await client.get("/api/v1/workouts", headers=h)).json() == []
    assert (await put_workouts(client, h, dev, [w]))["inserted"] == 0  # verspäteter Batch legt Gelöschtes nicht neu an


async def test_route_chunks_are_idempotent_and_processed(client):
    h, dev = await setup(client)
    w = workout(minutes=13, km=2.5)
    await put_workouts(client, h, dev, [w])
    pts = route_points()
    assert (await upload_route(client, h, dev, w["hk_uuid"], pts[:10]))["point_count"] == 10
    assert (await upload_route(client, h, dev, w["hk_uuid"], pts[10:], offset=10))["point_count"] == 26
    assert (await upload_route(client, h, dev, w["hk_uuid"], pts[10:], offset=10))["point_count"] == 26  # Wiederholung ohne Doppelung
    async with session_maker()() as db:
        assert await db.scalar(select(func.count()).select_from(RoutePoint)) == 26
    wid = (await client.get("/api/v1/workouts", headers=h)).json()[0]
    assert wid["has_route"] is True
    # Pulswerte entlang der Route
    await client.post("/api/v1/sync/batches", headers=h, json={
        "batch_id": str(uuid.uuid4()), "device_id": dev, "data_type": HR, "anchor": None, "history_complete": False,
        "samples": [{"hk_uuid": str(uuid.uuid4()), "start": (T0 + timedelta(seconds=s)).isoformat(),
                     "end": (T0 + timedelta(seconds=s + 5)).isoformat(), "value": 120 + s / 10, "unit": "count/min"} for s in range(0, 780, 10)]})
    r = (await client.get(f"/api/v1/workouts/{wid['id']}/route", headers=h)).json()
    assert abs(r["distance_m"] - 2500) < 5 and len(r["splits"]) == 2 and r["bounds"][1] == 47
    assert r["profile"][5]["hr"] is not None and r["start"] == [8, 47.0] and len(r["coordinates"]) == 26
    assert r["ascent_m"] > 0


async def test_route_requires_existing_workout_and_valid_points(client):
    h, dev = await setup(client)
    r = await client.post(f"/api/v1/sync/workouts/{uuid.uuid4()}/route", headers=h, json={"device_id": dev, "offset": 0, "points": route_points(2)})
    assert r.status_code == 404
    w = workout()
    await put_workouts(client, h, dev, [w])
    bad = route_points(2)
    bad[0]["lat"] = 123
    assert (await client.post(f"/api/v1/sync/workouts/{w['hk_uuid']}/route", headers=h, json={"device_id": dev, "offset": 0, "points": bad})).status_code == 422
    wid = (await client.get("/api/v1/workouts", headers=h)).json()[0]["id"]
    assert (await client.get(f"/api/v1/workouts/{wid}/route", headers=h)).status_code == 404  # keine Route


async def test_routes_and_workouts_are_private(client):
    h, dev = await setup(client)
    w = workout(minutes=13, km=2.5)
    await put_workouts(client, h, dev, [w])
    await upload_route(client, h, dev, w["hk_uuid"], route_points())
    wid = (await client.get("/api/v1/workouts", headers=h)).json()[0]["id"]
    hb, _ = await setup(client, "b@example.com")
    assert (await client.get("/api/v1/workouts", headers=hb)).json() == []
    for path in (f"/api/v1/workouts/{wid}", f"/api/v1/workouts/{wid}/route"):
        assert (await client.get(path, headers=hb)).status_code == 404
    assert (await client.get(f"/api/v1/workouts/compare?ids={wid},{wid}", headers=hb)).status_code == 404
    assert (await client.get(f"/api/v1/workouts/{wid}")).status_code == 401


async def test_detail_zones_preferences_and_compare(client):
    h, dev = await setup(client)
    a, b = workout(minutes=10, km=2), workout(minutes=20, km=4, start=T0 + timedelta(days=2))
    await put_workouts(client, h, dev, [a, b])
    # 10 Minuten Puls: 5 min bei 100 (Z1 bei maxHR 190: 95–114), 5 min bei 170 (Z5: 171+ nein, Z4: 152–170)
    samples = [{"hk_uuid": str(uuid.uuid4()), "start": (T0 + timedelta(seconds=s)).isoformat(), "end": (T0 + timedelta(seconds=s + 10)).isoformat(),
                "value": 100 if s < 300 else 175, "unit": "count/min"} for s in range(0, 600, 10)]
    await client.post("/api/v1/sync/batches", headers=h, json={"batch_id": str(uuid.uuid4()), "device_id": dev, "data_type": HR, "samples": samples, "anchor": None, "history_complete": False})
    lst = (await client.get("/api/v1/workouts", headers=h)).json()
    first = next(x for x in lst if x["distance_m"] == 2000)
    d = (await client.get(f"/api/v1/workouts/{first['id']}", headers=h)).json()
    z = {x["zone"]: x["seconds"] for x in d["zones"]}
    assert z[1] == 300 and z[5] == 300 and d["max_hr_setting"] == 190 and d["statistics"][0]["stat_type"] == HR
    # Höhere maximale Herzfrequenz verschiebt die Zonen
    assert (await client.put("/api/v1/me/preferences", headers=h, json={"max_hr": 200})).json()["max_hr"] == 200
    z2 = {x["zone"]: x["seconds"] for x in (await client.get(f"/api/v1/workouts/{first['id']}", headers=h)).json()["zones"]}
    assert z2[4] == 300 and z2[5] == 0  # 175 bpm = 87,5 % von 200
    assert (await client.put("/api/v1/me/preferences", headers=h, json={"max_hr": 50})).status_code == 422
    ids = ",".join(x["id"] for x in lst)
    cmp = (await client.get(f"/api/v1/workouts/compare?ids={ids}", headers=h)).json()
    assert len(cmp["items"]) == 2 and cmp["items"][0]["pace_s_per_km"] > 0
    assert (await client.get(f"/api/v1/workouts/compare?ids={first['id']}", headers=h)).status_code == 422


async def test_summary_by_sport_and_period(client):
    h, dev = await setup(client)
    await put_workouts(client, h, dev, [
        workout(60, 30, "cycling", T0), workout(90, 45, "cycling", T0 + timedelta(days=40)),
        workout(30, 5, "running", T0 + timedelta(days=1))])
    s = (await client.get("/api/v1/workouts/summary?group=year&from=2026-01-01&to=2026-12-31", headers=h)).json()
    cyc = next(t for t in s["totals"] if t["activity"] == "cycling")
    assert cyc["count"] == 2 and cyc["distance_m"] == 75_000 and cyc["duration_s"] == 150 * 60
    months = (await client.get("/api/v1/workouts/summary?group=month", headers=h)).json()["rows"]
    assert {r["period"] for r in months if r["activity"] == "cycling"} == {"2026-05-01", "2026-06-01"}
    assert (await client.get("/api/v1/workouts/summary?group=hour", headers=h)).status_code == 422


async def test_activity_rings_and_ecg(client):
    h, dev = await setup(client)
    body = {"batch_id": str(uuid.uuid4()), "device_id": dev, "anchor": "2026-05-02", "history_complete": True, "summaries": [
        {"day": "2026-05-01", "active_energy_kcal": 520, "active_energy_goal": 500, "exercise_min": 35, "exercise_goal": 30, "stand_hours": 12, "stand_goal": 12},
        {"day": "2026-05-02", "active_energy_kcal": 300, "active_energy_goal": 500}]}
    assert (await client.post("/api/v1/sync/activity-summaries", headers=h, json=body)).json()["inserted"] == 2
    body2 = {**body, "batch_id": str(uuid.uuid4()), "summaries": [{"day": "2026-05-02", "active_energy_kcal": 450, "active_energy_goal": 500}]}
    assert (await client.post("/api/v1/sync/activity-summaries", headers=h, json=body2)).json()["inserted"] == 0  # Aktualisierung, kein neuer Tag
    rings = (await client.get("/api/v1/activity/rings?from=2026-05-01&to=2026-05-31", headers=h)).json()
    assert [r["active_energy_kcal"] for r in rings] == [520, 450]
    e = {"hk_uuid": str(uuid.uuid4()), "start": T0.isoformat(), "sampling_frequency": 511.5, "classification": "sinusRhythm", "average_hr": 62,
         "symptoms": ["fatigue"], "voltages_uv": [1.5, -2.0, 3.25]}
    eb = {"batch_id": str(uuid.uuid4()), "device_id": dev, "records": [e], "deleted_uuids": [], "anchor": "x", "history_complete": True}
    assert (await client.post("/api/v1/sync/ecg", headers=h, json=eb)).json()["inserted"] == 1
    assert (await client.post("/api/v1/sync/ecg", headers=h, json={**eb, "batch_id": str(uuid.uuid4())})).json()["inserted"] == 0
    lst = (await client.get("/api/v1/ecg", headers=h)).json()
    assert lst[0]["classification"] == "sinusRhythm" and lst[0]["has_waveform"] is True and "voltages_uv" not in lst[0]
    d = (await client.get(f"/api/v1/ecg/{lst[0]['id']}", headers=h)).json()
    assert d["voltages_uv"] == [1.5, -2.0, 3.25] and "Keine Diagnose" in d["note"]
    hb, _ = await setup(client, "b@example.com")
    assert (await client.get(f"/api/v1/ecg/{lst[0]['id']}", headers=hb)).status_code == 404
    assert (await client.get("/api/v1/ecg", headers=hb)).json() == []


async def test_public_config_requires_login_and_exposes_only_map(client):
    assert (await client.get("/api/v1/config")).status_code == 401
    h, _ = await setup(client)
    c = (await client.get("/api/v1/config", headers=h)).json()
    assert set(c) == {"map"} and c["map"]["tiles"] and "{z}" in c["map"]["tiles"][0]


async def test_mapkit_token_only_when_configured_and_signed_correctly(client, monkeypatch):
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    import jwt as pyjwt

    from health_api.config import get_settings

    h, _ = await setup(client)
    assert (await client.get("/api/v1/config/mapkit-token", headers=h)).status_code == 404
    assert (await client.get("/api/v1/config", headers=h)).json()["map"]["provider"] == "osm"

    key = ec.generate_private_key(ec.SECP256R1())
    pem = key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()).decode()
    pub = key.public_key()
    monkeypatch.setenv("HEALTH_MAPKIT_TEAM_ID", "TEAM123456")
    monkeypatch.setenv("HEALTH_MAPKIT_KEY_ID", "KEYID12345")
    monkeypatch.setenv("HEALTH_MAPKIT_PRIVATE_KEY", pem.replace("\n", "\\n"))  # als Einzeiler aus .env
    monkeypatch.setenv("HEALTH_MAPKIT_ORIGIN", "https://health.example.ch")
    get_settings.cache_clear()
    try:
        assert (await client.get("/api/v1/config", headers=h)).json()["map"]["provider"] == "apple"
        r = await client.get("/api/v1/config/mapkit-token", headers=h)
        assert r.status_code == 200 and r.json()["expires_in"] == 1800
        tok = r.json()["token"]
        assert pyjwt.get_unverified_header(tok) == {"alg": "ES256", "kid": "KEYID12345", "typ": "JWT"}
        claims = pyjwt.decode(tok, pub, algorithms=["ES256"])
        assert claims["iss"] == "TEAM123456" and claims["origin"] == "https://health.example.ch" and claims["exp"] - claims["iat"] == 1800
        assert "PRIVATE KEY" not in (await client.get("/api/v1/config", headers=h)).text
        assert (await client.get("/api/v1/config/mapkit-token")).status_code == 401
        monkeypatch.setenv("HEALTH_MAPKIT_PRIVATE_KEY", "kein-gueltiger-schluessel")
        get_settings.cache_clear()
        assert (await client.get("/api/v1/config/mapkit-token", headers=h)).status_code == 503
    finally:
        get_settings.cache_clear()
