"""Schalter «nur iOS / nur Android»: Werte und Kennzahlen entstehen nur aus der gewählten Plattform."""
from .test_origin import DAY, STEPS, _device, _sample, _upload, _workout
from .helpers import make_user

SLEEP = "HKCategoryTypeIdentifierSleepAnalysis"


def _only(head, platform):
    return {**head, "X-Data-Platform": platform}


async def test_filter_applies_to_values_workouts_sleep_and_rings(client):
    await make_user()
    ios, ios_dev = await _device(client, "ios")
    droid, droid_dev = await _device(client, "android")
    await _upload(client, ios, ios_dev, [_sample(300, "Apple Watch")])
    await _upload(client, droid, droid_dev, [_sample(500, "Watch Pixel", record="s1", offset=10)])
    await _workout(client, ios, ios_dev)
    await _workout(client, droid, droid_dev, minutes=300, record="w")
    for head, dev, value in ((ios, ios_dev, 0), (droid, droid_dev, 4)):
        r = await client.post("/api/v1/sync/batches", headers=head, json={
            "batch_id": f"00000000-0000-0000-0000-00000000000{value}", "device_id": dev, "data_type": SLEEP,
            "samples": [{**_sample(None, "S", offset=value, key=f"sleep{value}"), "category_value": 4}]})
        assert r.status_code == 200, r.text
    rings = {"batch_id": "00000000-0000-0000-0000-0000000000aa", "device_id": ios_dev,
             "summaries": [{"day": "2026-05-04", "exercise_min": 30}]}
    assert (await client.post("/api/v1/sync/activity-summaries", headers=ios, json=rings)).status_code == 200

    async def get(path, platform=None, **params):
        head = _only(ios, platform) if platform else ios
        r = await client.get(f"/api/v1{path}", headers=head, params=params)
        assert r.status_code == 200, r.text
        return r.json()

    for platform, total, count in ((None, 500, 2), ("apple_health", 300, 1), ("health_connect", 500, 1)):
        series = await get("/data/series", platform, type=STEPS, **DAY)
        assert [p["sum"] for p in series["points"]] == [total], platform
        assert len(await get("/workouts", platform)) == count
        assert (await get("/workouts/summary", platform, group="none"))["totals"][0]["count"] == count
        types = {t["type"]: t for t in await get("/data/types", platform)}
        assert types[STEPS]["count"] == (2 if platform is None else 1)
        assert types[SLEEP]["count"] == (2 if platform is None else 1)
        assert await get("/data/platforms", platform) == ["apple_health", "health_connect"]
        latest = await get("/data/latest", platform, types=STEPS)
        assert latest[0]["origin"] == (platform or "health_connect")
    nights = await get("/sleep/nights", "apple_health", **{"from": "2026-05-04", "to": "2026-05-04"})
    assert [n["origins"] for n in nights["nights"]] == [["apple_health"]]
    assert await get("/activity/rings", "health_connect", **DAY) == []
    assert len(await get("/activity/rings", "apple_health", **DAY)) == 1
    # Ungültige Werte und Nicht-Auswertungen bleiben ungefiltert.
    assert len(await get("/workouts", "quatsch")) == 2
    status = (await client.get("/api/v1/sync/status", headers=_only(ios, "health_connect"))).json()
    assert status["total_samples"] == 4
