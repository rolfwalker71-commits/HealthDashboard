"""Check-up: bereichsübergreifende Befunde mit Schweregrad, Belegen und Hilfestellungen."""
import random
from datetime import UTC, datetime, timedelta

from health_api.catalog import types_by_id
from health_api.checkup import ADVICE, METRICS, advice_for
from health_api.db import session_maker
from health_api.ai.tools import ToolContext, run_tool

from .helpers_reports import HRV, RHR, STEPS, seed_daily, seed_sleep, seed_workouts, user_headers
from .test_sharing import family

URL = "/api/v1/insights/checkup"
SPO2 = "HKQuantityTypeIdentifierOxygenSaturation"
TODAY = datetime.now(UTC).date()


def span(first: int, last: int) -> list:
    return [TODAY - timedelta(days=i) for i in range(first, last + 1)]


def noisy(days, centre, spread, seed=1):
    rnd = random.Random(seed)
    return {d: centre + rnd.uniform(-spread, spread) for d in days}


def by_id(res: dict) -> dict:
    return {f["id"]: f for f in res["findings"]}


async def test_checkup_without_data_is_empty_and_marks_areas_as_not_assessed(client):
    _, h = await user_headers(client)
    res = (await client.get(URL, headers=h)).json()
    assert res["findings"] == [] and res["note"] == "statistical_only"
    assert res["coverage"]["metrics_with_data"] == 0 and res["coverage"]["metrics_evaluated"] == 0
    assert {a["status"] for a in res["areas"]} == {"no_data"}  # fehlende Daten sind nicht «in Ordnung»


async def test_checkup_connects_adverse_trends_across_areas(client):
    u, h = await user_headers(client)
    await seed_daily(u.id, RHR, noisy(span(8, 70), 55, 1) | {d: 65.0 for d in span(0, 6)})
    await seed_daily(u.id, HRV, noisy(span(8, 70), 55, 3, seed=2) | {d: 35.0 for d in span(0, 6)})
    await seed_sleep(u.id, noisy(span(8, 40), 7.5, 0.4, seed=5) | {d: 5.0 for d in span(0, 6)})
    res = (await client.get(URL, headers=h)).json()
    f = by_id(res)
    assert f["trend:resting_hr"]["severity"] == "notice" and f["trend:resting_hr"]["evidence"]["direction"] == "up"
    assert f["trend:resting_hr"]["evidence"]["recent"] > f["trend:resting_hr"]["evidence"]["baseline"]
    assert f["trend:hrv"]["evidence"]["direction"] == "down"
    assert f["trend:hrv"]["types"] == [HRV]
    pattern = f["pattern:recovery_strain"]
    assert pattern["severity"] == "attention" and set(pattern["metrics"]) >= {"resting_hr", "hrv", "sleep_h"}
    assert "recovery_focus" in pattern["advice"] and "sleep_more" in pattern["advice"]
    # Kurzer Schlaf ist zugleich ein Richtwert-Befund; die Trendmeldung desselben Werts entfällt dafür
    assert f["ref:sleep_short"]["severity"] == "notice" and "trend:sleep_h" not in f
    assert res["findings"][0]["severity"] == "attention"  # nach Schweregrad sortiert
    status = {a["area"]: a["status"] for a in res["areas"]}
    assert status["heart"] == "notice" and status["recovery"] == "attention" and status["sleep"] == "notice"
    assert status["mobility"] == "no_data"


async def test_checkup_reports_favorable_trends_as_positive(client):
    u, h = await user_headers(client)
    await seed_daily(u.id, RHR, noisy(span(8, 70), 60, 1) | {d: 54.0 for d in span(0, 6)})
    await seed_daily(u.id, HRV, noisy(span(8, 70), 45, 2, seed=3) | {d: 58.0 for d in span(0, 6)})
    res = (await client.get(URL, headers=h)).json()
    f = by_id(res)
    assert f["trend:resting_hr"]["severity"] == "positive" and f["trend:resting_hr"]["advice"] == ["keep_going"]
    assert f["pattern:fitness_gain"]["severity"] == "positive"
    assert all(x["severity"] == "positive" for x in res["findings"])
    assert {a["area"]: a["status"] for a in res["areas"]}["heart"] == "ok"


async def test_checkup_reference_value_oxygen_saturation_in_percent_with_doctor_hint(client):
    u, h = await user_headers(client)
    await seed_daily(u.id, SPO2, {d: 0.90 for d in span(0, 5)})  # HealthKit liefert Anteile
    res = (await client.get(URL, headers=h)).json()
    f = by_id(res)["ref:spo2"]
    assert f["severity"] == "attention" and f["see_doctor"] is True and "see_doctor" in f["advice"]
    assert f["evidence"]["value"] == 90.0 and f["evidence"]["unit"] == "%"
    # Messwerte im Normalbereich: kein Befund
    await seed_daily(u.id, SPO2, {d: 0.97 for d in span(6, 12)})
    other, ho = await user_headers(client, "b@example.com")
    await seed_daily(other.id, SPO2, {d: 0.97 for d in span(0, 5)})
    assert "ref:spo2" not in by_id((await client.get(URL, headers=ho)).json())


async def test_checkup_training_load_and_missing_rest_day(client):
    u, h = await user_headers(client)
    await seed_workouts(u.id, [(TODAY - timedelta(days=i), "running", 8.0, 50.0, 500.0) for i in range(8, 28, 4)])
    await seed_workouts(u.id, [(TODAY - timedelta(days=i), "running", 15.0, 120.0, 1200.0) for i in range(0, 7)])
    f = by_id((await client.get(URL, headers=h)).json())
    assert f["ref:training_load"]["severity"] in {"notice", "attention"} and f["ref:training_load"]["evidence"]["ratio"] > 1.3
    assert "easy_day" in f["ref:training_load"]["advice"]
    assert "ref:no_rest_day" in f and f["ref:no_rest_day"]["advice"] == ["rest_day"]


async def test_checkup_flags_data_gap_when_watch_stopped_syncing(client):
    u, h = await user_headers(client)
    await seed_daily(u.id, STEPS, {d: 8000.0 for d in span(8, 40)})
    f = by_id((await client.get(URL, headers=h)).json())
    assert f["gap:steps"]["severity"] == "info" and f["gap:steps"]["advice"] == ["check_device"]
    assert f["gap:steps"]["evidence"]["days_without"] >= 8


async def test_checkup_respects_sharing_categories(client):
    owner, ho = await user_headers(client, "o@example.com")
    viewer, hv = await user_headers(client, "v@example.com")
    await family(owner, viewer)
    await seed_daily(owner.id, RHR, noisy(span(8, 70), 55, 1) | {d: 66.0 for d in span(0, 6)})
    await seed_daily(owner.id, STEPS, {d: 3000.0 for d in span(1, 8)})  # Kategorie «activity»
    assert (await client.get(URL, headers=hv, params={"owner": str(owner.id)})).status_code == 403
    r = await client.put(f"/api/v1/sharing/grants/{viewer.id}", headers=ho, json={"categories": ["heart"]})
    assert r.status_code in (200, 201)
    f = by_id((await client.get(URL, headers=hv, params={"owner": str(owner.id)})).json())
    assert "trend:resting_hr" in f and "ref:steps_low" not in f  # Aktivität nicht freigegeben


def test_checkup_uses_only_non_sensitive_known_types_and_has_advice_texts():
    cat = types_by_id()
    for m in METRICS:
        if not m.type.startswith("virtual:"):
            assert m.type in cat and not cat[m.type]["sensitive"], m.key
    keys = {m.key for m in METRICS}
    assert len(keys) == len(METRICS)
    for key in keys:
        for adverse, favorable in ((True, False), (False, True), (False, False)):
            assert set(advice_for(key, adverse, favorable)) <= set(ADVICE), key


async def test_coach_tool_returns_named_findings_with_advice_hints(client):
    u, _ = await user_headers(client)
    await seed_daily(u.id, RHR, noisy(span(8, 70), 55, 1) | {d: 65.0 for d in span(0, 6)})
    await seed_daily(u.id, HRV, noisy(span(8, 70), 55, 3, seed=2) | {d: 35.0 for d in span(0, 6)})
    async with session_maker()() as db:
        from health_api.models import User
        user = await db.get(User, u.id)
        ctx = ToolContext(db=db, user=user, today=TODAY, lang="de")
        out = await run_tool(ctx, "get_health_checkup", {})
        assert out.ok
        import json
        res = json.loads(out.content)
        pattern = next(f for f in res["findings"] if f["id"] == "pattern:recovery_strain")
        assert "Ruheherzfrequenz" in pattern["metrics"] and all(a["hint"] for a in pattern["advice"])
        assert "keine medizinische Beurteilung" in res["note"] and "explanation" in res
        bad = await run_tool(ctx, "get_health_checkup", {"user_id": "x"})
        assert not bad.ok  # keine Argumente erlaubt
