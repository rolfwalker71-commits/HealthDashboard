import uuid
from datetime import UTC, datetime, timedelta

from .helpers import bearer, login, make_user

STEPS = "HKQuantityTypeIdentifierStepCount"
HRV = "HKQuantityTypeIdentifierHeartRateVariabilitySDNN"
SLEEP = "HKCategoryTypeIdentifierSleepAnalysis"
DEV = {"name": "iPhone", "platform": "ios"}


async def setup(client):
    await make_user()
    t = (await login(client, device=DEV)).json()
    return bearer(t), t["device_id"]


async def upload(client, h, dev, type_, rows):
    """rows: [(start, value, category_value)]"""
    samples = [{"hk_uuid": str(uuid.uuid4()), "start": s.isoformat(), "end": (s + timedelta(minutes=5)).isoformat(), "value": v,
                "category_value": c, "unit": "count", "source_name": "Watch"} for s, v, c in rows]
    r = await client.post("/api/v1/sync/batches", headers=h, json={"batch_id": str(uuid.uuid4()), "device_id": dev, "data_type": type_,
                          "samples": samples, "anchor": None, "history_complete": False})
    assert r.status_code == 200, r.text


def day(n, hour=10):
    return datetime(2026, 3, 1, hour, 0, tzinfo=UTC) + timedelta(days=n)


async def test_series_aligned_with_gaps_not_zero(client):
    h, dev = await setup(client)
    await upload(client, h, dev, STEPS, [(day(0), 1000, None), (day(1), 2000, None), (day(3), 4000, None)])
    await upload(client, h, dev, HRV, [(day(1), 50, None), (day(2), 60, None)])
    r = (await client.get(f"/api/v1/analysis/series?types={STEPS},{HRV}&from=2026-03-01&to=2026-03-10", headers=h)).json()
    assert r["buckets"] == ["2026-03-01", "2026-03-02", "2026-03-03", "2026-03-04"]
    steps, hrv = r["series"]
    assert steps["values"] == [1000, 2000, None, 4000] and steps["stat"] == "sum"
    assert hrv["values"] == [None, 50, 60, None] and hrv["stat"] == "avg"
    assert (await client.get("/api/v1/analysis/series?types=Nope", headers=h)).status_code == 404
    assert (await client.get("/api/v1/analysis/series?types=", headers=h)).status_code == 422


async def test_stats_trend_and_change(client):
    h, dev = await setup(client)
    await upload(client, h, dev, STEPS, [(day(i), 1000 + 100 * i, None) for i in range(10)])
    s = (await client.get(f"/api/v1/analysis/stats?type={STEPS}", headers=h)).json()
    assert s["n"] == 10 and s["min"] == 1000 and s["max"] == 1900 and s["median"] == 1450 and s["sum"] == 14500
    assert abs(s["trend_slope_per_interval"] - 100) < 1e-9 and abs(s["trend_total_change"] - 900) < 1e-9
    assert s["half_change_ratio"] > 0 and s["stddev"] > 0
    assert (await client.get(f"/api/v1/analysis/stats?type={STEPS}&stat=median", headers=h)).status_code == 422


async def test_correlation_with_lag_and_caveat(client):
    h, dev = await setup(client)
    n = 14
    await upload(client, h, dev, STEPS, [(day(i), 1000 + 300 * i + (i % 3) * 50, None) for i in range(n)])
    await upload(client, h, dev, HRV, [(day(i), 40 + i * 2 + (i % 2), None) for i in range(n)])
    c = (await client.get(f"/api/v1/analysis/correlation?a={STEPS}&b={HRV}", headers=h)).json()
    assert c["enough_data"] and c["n"] == n and c["pearson"] > 0.9 and c["p_value"] < 0.001 and c["note"] == "causation_warning"
    lag = (await client.get(f"/api/v1/analysis/correlation?a={STEPS}&b={HRV}&lag=2", headers=h)).json()
    assert lag["n"] == n - 2
    few = (await client.get(f"/api/v1/analysis/correlation?a={STEPS}&b={HRV}&from=2026-03-01&to=2026-03-03", headers=h)).json()
    assert few["enough_data"] is False and few["pearson"] is None


async def test_virtual_sleep_series_correlate_with_hrv(client):
    h, dev = await setup(client)
    hrv = []
    # Schlafblöcke als einzelne Intervalle mit korrekter Länge hochladen
    samples = []
    for i in range(10):
        asleep_h = 6 + (i % 4)
        end = datetime(2026, 3, 1, 6, 0, tzinfo=UTC) + timedelta(days=i + 1)
        samples.append({"hk_uuid": str(uuid.uuid4()), "start": (end - timedelta(hours=asleep_h)).isoformat(), "end": end.isoformat(),
                        "category_value": 1, "source_name": "Watch"})
        hrv.append((end + timedelta(hours=2), 40 + asleep_h * 5, None))
    r = await client.post("/api/v1/sync/batches", headers=h, json={"batch_id": str(uuid.uuid4()), "device_id": dev, "data_type": SLEEP,
                          "samples": samples, "anchor": None, "history_complete": False})
    assert r.status_code == 200
    await upload(client, h, dev, HRV, hrv)
    s = (await client.get("/api/v1/analysis/series?types=virtual:sleep_asleep_h&from=2026-03-01&to=2026-03-31", headers=h)).json()
    assert [round(v, 1) for v in s["series"][0]["values"][:4]] == [6.0, 7.0, 8.0, 9.0]
    c = (await client.get(f"/api/v1/analysis/correlation?a=virtual:sleep_asleep_h&b={HRV}&from=2026-03-01&to=2026-03-31", headers=h)).json()
    assert c["enough_data"] and c["pearson"] > 0.99
    cat = (await client.get("/api/v1/analysis/catalog", headers=h)).json()
    assert any(x["id"] == "virtual:sleep_asleep_h" and x["name"]["de"] == "Schlafdauer" for x in cat)
    nights = (await client.get("/api/v1/sleep/nights?from=2026-03-01&to=2026-03-31", headers=h)).json()
    assert nights["summary"]["nights"] == 10 and nights["nights"][0]["asleep_s"] == 6 * 3600
    d = (await client.get("/api/v1/sleep/nights/2026-03-02", headers=h)).json()
    assert d["segments"] and d["avg_hr"] is None
    assert (await client.get("/api/v1/sleep/nights/2026-01-01", headers=h)).status_code == 404
    assert (await client.get("/api/v1/sleep/nights?from=2024-01-01&to=2026-03-31", headers=h)).status_code == 422


async def test_export_csv_and_json(client):
    h, dev = await setup(client)
    await upload(client, h, dev, STEPS, [(day(0), 1000, None), (day(1), 2500.5, None)])
    r = await client.get(f"/api/v1/analysis/export?types={STEPS}&format=csv", headers=h)
    assert r.status_code == 200 and "attachment" in r.headers["content-disposition"]
    lines = r.text.lstrip("﻿").splitlines()
    assert lines[0].startswith("Datum;") and lines[1].startswith("01.03.2026;1000") and lines[2].startswith("02.03.2026;2500.5")
    iso = await client.get(f"/api/v1/analysis/export?types={STEPS}&format=json&date_format=iso", headers=h)
    assert iso.json()["series"][0]["points"][0] == {"date": "2026-03-01", "value": 1000}
    assert (await client.get(f"/api/v1/analysis/export?types={STEPS}&format=pdf", headers=h)).status_code == 422
    assert (await client.get(f"/api/v1/analysis/export?types={STEPS}")).status_code == 401
