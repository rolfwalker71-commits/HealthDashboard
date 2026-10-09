import json
import uuid
from datetime import UTC, date, datetime, timedelta

from health_api.ai.tools import TOOLS, ToolContext, run_tool, tool_specs, validate_args
from health_api.db import session_maker
from health_api.models import ActivitySummary, DailyAggregate, HealthSample, Workout

from .ai_helpers import HRV, MENSTRUAL, STEPS, WEIGHT
from .helpers import make_user

TODAY = date(2026, 4, 1)


async def add_series(db, user, type_, values: dict[date, float]):
    for d, v in values.items():
        db.add(DailyAggregate(user_id=user.id, type=type_, day=d, count=1, sum=v, min=v, max=v, avg=v))
    await db.commit()


async def add_sample(db, user, type_, value, when, category=None):
    db.add(HealthSample(user_id=user.id, hk_uuid=uuid.uuid4(), type=type_, start_at=when, end_at=when, value=value, unit="kg",
                        category_value=category, source_name="Waage"))
    await db.commit()


def add_workout(db, user, when, name="cycling", km=20.0, minutes=60):
    db.add(Workout(user_id=user.id, hk_uuid=uuid.uuid4(), activity_type=13, activity_name=name, start_at=when,
                   end_at=when + timedelta(minutes=minutes), duration_s=minutes * 60, distance_m=km * 1000, energy_kcal=500,
                   elevation_gain_m=100, has_route=True))


async def call(ctx, name, args):
    out = await run_tool(ctx, name, args)
    return out.ok, json.loads(out.content)


async def test_tools_are_bound_to_the_user_even_if_model_passes_foreign_id(engine):
    a, b = await make_user("a@example.com"), await make_user("b@example.com")
    async with session_maker()() as db:
        await add_sample(db, b, WEIGHT, 99.9, datetime(2026, 3, 30, 7, tzinfo=UTC))
        await add_series(db, b, WEIGHT, {TODAY - timedelta(days=i): 99.9 for i in range(5)})
        await add_sample(db, a, WEIGHT, 70.5, datetime(2026, 3, 29, 7, tzinfo=UTC))
        ctx = ToolContext(db=db, user=a, today=TODAY)
        ok, res = await call(ctx, "get_latest", {"types": [WEIGHT]})
        assert ok and res["latest"][0]["value"] == 70.5
        # Das Modell versucht eine fremde ID: unbekannte Argumente werden abgelehnt, nichts wird geliefert.
        for name, args in (("get_latest", {"types": [WEIGHT], "user_id": str(b.id)}),
                           ("get_series", {"type": WEIGHT, "user_id": str(b.id)}),
                           ("get_stats", {"type": WEIGHT, "user": str(b.id)})):
            ok, res = await call(ctx, name, args)
            assert not ok and res["error"] == "invalid_argument"
            assert "99.9" not in json.dumps(res)
        # Für A enthält die Reihe nur A-Daten (keine B-Werte).
        ok, res = await call(ctx, "get_series", {"type": WEIGHT, "from": "2026-03-20", "to": "2026-04-01"})
        assert ok and res["points"] == []
        # B hat die Reihe in seinem eigenen Kontext
        ok, res = await call(ToolContext(db=db, user=b, today=TODAY), "get_series", {"type": WEIGHT, "from": "2026-03-20", "to": "2026-04-01"})
        assert ok and len(res["points"]) == 5 and res["points"][0]["value"] == 99.9


async def test_user_isolation_for_workouts_sleep_rings(engine):
    a, b = await make_user("a@example.com"), await make_user("b@example.com")
    async with session_maker()() as db:
        add_workout(db, b, datetime(2026, 3, 20, 8, tzinfo=UTC), km=77)
        db.add(ActivitySummary(user_id=b.id, day=date(2026, 3, 20), active_energy_kcal=999, active_energy_goal=500))
        await db.commit()
        ctx = ToolContext(db=db, user=a, today=TODAY)
        ok, res = await call(ctx, "list_workouts", {"from": "2026-03-01", "to": "2026-04-01"})
        assert ok and res["workouts"] == []
        ok, res = await call(ctx, "get_workouts_summary", {"from": "2026-03-01", "to": "2026-04-01"})
        assert ok and res["totals"] == [] and "message" in res
        ok, res = await call(ctx, "get_activity_rings", {"from": "2026-03-01", "to": "2026-04-01"})
        assert ok and res["days"] == [] and "999" not in json.dumps(res)
        ok, res = await call(ctx, "get_sleep_summary", {"from": "2026-03-01", "to": "2026-04-01"})
        assert ok and res["nights_with_data"] == 0 and res["nights"] == []


async def test_sensitive_data_is_locked_without_consent(engine):
    a = await make_user()
    async with session_maker()() as db:
        await add_series(db, a, MENSTRUAL, {TODAY - timedelta(days=i): 1 for i in range(10)})
        await add_sample(db, a, MENSTRUAL, None, datetime(2026, 3, 30, 7, tzinfo=UTC), category=2)
        await add_series(db, a, STEPS, {TODAY - timedelta(days=i): 1000 + i for i in range(10)})
        locked, free = ToolContext(db=db, user=a, today=TODAY), ToolContext(db=db, user=a, today=TODAY, sensitive=True)
        for name, args in (("get_series", {"type": MENSTRUAL}), ("get_stats", {"type": MENSTRUAL}),
                           ("get_correlation", {"type_a": MENSTRUAL, "type_b": STEPS}),
                           ("compare_periods", {"type": MENSTRUAL, "a_from": "2026-03-01", "a_to": "2026-03-10",
                                                "b_from": "2026-03-11", "b_to": "2026-03-20"})):
            ok, res = await call(locked, name, args)
            assert not ok and res["error"] == "not_released", name
        ok, res = await call(locked, "get_latest", {"types": [MENSTRUAL, STEPS]})
        assert ok and res["latest"][0]["error"] == "not_released" and "value" not in res["latest"][0]
        ok, res = await call(locked, "list_available_metrics", {})
        assert ok and MENSTRUAL not in json.dumps(res) and res["sensitive_data_not_released"] is True
        ok, res = await call(locked, "get_series", {"type": "MenstrualFlow"})  # Kurzform umgeht die Sperre nicht
        assert not ok and res["error"] == "not_released"
        # mit Zustimmung
        ok, res = await call(free, "get_series", {"type": MENSTRUAL, "from": "2026-03-20", "to": "2026-04-01"})
        assert ok and len(res["points"]) == 10
        ok, res = await call(free, "list_available_metrics", {})
        assert MENSTRUAL in json.dumps(res)


async def test_clinical_and_unsupported_types_are_never_available(engine):
    a = await make_user()
    async with session_maker()() as db:
        for ctx in (ToolContext(db=db, user=a, today=TODAY), ToolContext(db=db, user=a, today=TODAY, sensitive=True)):
            for t in ("HKClinicalTypeIdentifierLabResultRecord", "HKElectrocardiogramType", "HKWorkoutRoute", "HKCharacteristicTypeIdentifierBloodType"):
                ok, res = await call(ctx, "get_series", {"type": t})
                assert not ok and res["error"] in ("not_available", "not_released"), (t, res)


async def test_series_stats_correlation_compare(engine):
    a = await make_user()
    async with session_maker()() as db:
        days = [date(2026, 3, 1) + timedelta(days=i) for i in range(20)]
        await add_series(db, a, STEPS, {d: 1000 + 100 * i for i, d in enumerate(days)})
        await add_series(db, a, HRV, {d: 40 + (i % 5) * 2 + i for i, d in enumerate(days) if i != 7})
        ctx = ToolContext(db=db, user=a, today=TODAY)
        ok, res = await call(ctx, "get_series", {"type": "StepCount", "from": "2026-03-01", "to": "2026-03-31", "interval": "week"})
        assert ok and res["statistic"] == "sum" and res["interval"] == "week" and res["count"] == 4
        ok, res = await call(ctx, "get_stats", {"type": STEPS, "from": "2026-03-01", "to": "2026-03-31"})
        assert ok and res["n"] == 20 and res["min"] == 1000 and res["max"] == 2900
        assert abs(res["trend"]["slope_per_interval"] - 100) < 1e-3 and res["intervals_in_range"] == 31 and res["intervals_with_data"] == 20
        ok, res = await call(ctx, "get_stats", {"type": HRV, "from": "2026-03-01", "to": "2026-03-20"})
        assert ok and res["intervals_with_data"] == 19  # fehlender Tag ist fehlend, nicht 0
        ok, res = await call(ctx, "get_correlation", {"type_a": STEPS, "type_b": HRV, "from": "2026-03-01", "to": "2026-03-31"})
        assert ok and res["enough_data"] and res["pairs"] == 19 and res["pearson"] > 0.9
        assert "Ursache" in res["note"] or "causation" in res["note"]
        ok, res = await call(ToolContext(db=db, user=a, today=TODAY, lang="en"), "get_correlation",
                             {"type_a": STEPS, "type_b": HRV, "lag": 1, "from": "2026-03-01", "to": "2026-03-31"})
        assert ok and "causation" in res["note"] and res["lag"] == 1
        ok, res = await call(ctx, "get_correlation", {"type_a": STEPS, "type_b": WEIGHT, "from": "2026-03-01", "to": "2026-03-31"})
        assert ok and res["enough_data"] is False and res["pairs"] == 0
        ok, res = await call(ctx, "compare_periods", {"type": STEPS, "a_from": "2026-03-01", "a_to": "2026-03-10",
                                                      "b_from": "2026-03-11", "b_to": "2026-03-20"})
        assert ok and res["period_a"]["mean_per_day"] == 1450 and res["period_b"]["mean_per_day"] == 2450
        assert res["change_b_vs_a"]["mean_per_day_change"] == 1000


async def test_workouts_tools(engine):
    a = await make_user()
    async with session_maker()() as db:
        for i in range(60):
            add_workout(db, a, datetime(2026, 1, 1, 8, tzinfo=UTC) + timedelta(days=i), km=10)
        add_workout(db, a, datetime(2026, 2, 1, 8, tzinfo=UTC), name="running", km=5)
        await db.commit()
        ctx = ToolContext(db=db, user=a, today=TODAY)
        ok, res = await call(ctx, "get_workouts_summary", {"from": "2026-01-01", "to": "2026-04-01", "activity": "Cycling"})
        assert ok and res["totals"][0]["distance_km"] == 600 and res["totals"][0]["count"] == 60
        ok, res = await call(ctx, "get_workouts_summary", {"from": "2026-01-01", "to": "2026-04-01", "group": "month"})
        assert ok and {r["period"] for r in res["rows"]} >= {"2026-01-01", "2026-02-01"}
        ok, res = await call(ctx, "list_workouts", {"from": "2026-01-01", "to": "2026-04-01", "limit": 50})
        assert ok and res["count"] == 50 and res["more_available"] and res["workouts"][0]["start"] > res["workouts"][1]["start"]
        assert "has_gps_route" not in res["workouts"][0]  # GPS-Hinweis nur mit Zustimmung für sensible Daten
        ok, res = await call(ToolContext(db=db, user=a, today=TODAY, sensitive=True), "list_workouts", {"limit": 1, "from": "2026-01-01"})
        assert res["workouts"][0]["has_gps_route"] is True
        ok, res = await call(ctx, "list_workouts", {"limit": 51})
        assert not ok and res["error"] == "invalid_argument"
        ok, res = await call(ctx, "get_workouts_summary", {"activity": "swimming", "from": "2026-01-01"})
        assert ok and res["totals"] == [] and set(res["available_activities"]) == {"cycling", "running"}


async def test_rings_summary(engine):
    a = await make_user()
    async with session_maker()() as db:
        db.add(ActivitySummary(user_id=a.id, day=date(2026, 3, 30), active_energy_kcal=600, active_energy_goal=500,
                               exercise_min=30, exercise_goal=30, stand_hours=12, stand_goal=12))
        db.add(ActivitySummary(user_id=a.id, day=date(2026, 3, 31), active_energy_kcal=300, active_energy_goal=500,
                               exercise_min=10, exercise_goal=30, stand_hours=12, stand_goal=12))
        await db.commit()
        ok, res = await call(ToolContext(db=db, user=a, today=TODAY), "get_activity_rings", {"from": "2026-03-01", "to": "2026-03-31"})
        assert ok and res["summary"] == dict(days_with_data=2, move_closed=1, exercise_closed=1, stand_closed=2, all_closed=1)


async def test_validation_and_limits(engine):
    a = await make_user()
    async with session_maker()() as db:
        ctx = ToolContext(db=db, user=a, today=TODAY)
        bad = [
            ("get_series", {"type": STEPS, "from": "2015-01-01", "to": "2026-01-01"}),   # > 5 Jahre
            ("get_series", {"type": STEPS, "from": "2026-02-01", "to": "2026-01-01"}),   # umgekehrt
            ("get_series", {"type": STEPS, "from": "01.02.2026"}),                         # Datumsformat
            ("get_series", {"type": STEPS, "from": "2026-13-45"}),
            ("get_series", {"type": STEPS, "interval": "hour"}),                           # Aufzählung
            ("get_series", {"type": STEPS, "statistic": "median"}),
            ("get_series", {"type": "Gibtsnicht"}),
            ("get_series", {}),                                                            # Pflichtargument
            ("get_series", {"type": 5}),
            ("get_series", {"type": STEPS, "sql": "select * from users"}),
            ("get_correlation", {"type_a": STEPS, "type_b": STEPS, "lag": 99}),
            ("get_latest", {"types": []}),
            ("get_latest", {"types": ["a"] * 11}),
            ("nope", {}),
            ("execute_sql", {"query": "select 1"}),
        ]
        for name, args in bad:
            ok, res = await call(ctx, name, args)
            assert not ok and "error" in res, (name, args)
        out = await run_tool(ctx, "get_series", "kein objekt")
        assert not out.ok
        # Exakt 5 Jahre sind erlaubt
        ok, _ = await call(ctx, "get_series", {"type": STEPS, "from": "2021-04-02", "to": "2026-04-01", "interval": "year"})
        assert ok


async def test_result_size_is_limited(engine):
    a = await make_user()
    async with session_maker()() as db:
        start = date(2025, 1, 1)
        await add_series(db, a, STEPS, {start + timedelta(days=i): float(i) for i in range(450)})
        ctx = ToolContext(db=db, user=a, today=TODAY)
        ok, res = await call(ctx, "get_series", {"type": STEPS, "from": "2025-01-01", "to": "2026-03-31"})
        assert ok and res["count"] == 400 and res["truncated"] is True
        assert res["points"][-1]["date"] == "2026-03-26"  # neueste Punkte bleiben erhalten


async def test_trace_contains_no_health_values_and_errors_are_results(engine):
    a = await make_user()
    async with session_maker()() as db:
        await add_series(db, a, STEPS, {TODAY: 12345})
        ctx = ToolContext(db=db, user=a, today=TODAY)
        await run_tool(ctx, "get_series", {"type": STEPS, "from": "2026-03-01"})
        await run_tool(ctx, "get_series", {"type": "x"})
        assert [(t["name"], t["ok"]) for t in ctx.trace] == [("get_series", True), ("get_series", False)]
        assert "12345" not in json.dumps(ctx.trace) and ctx.trace[1]["code"] == "unknown_type"


def test_no_free_sql_surface():
    """Kein Werkzeug nimmt SQL oder eine Benutzer-ID entgegen; Schemas verbieten zusätzliche Argumente."""
    assert set(TOOLS) == {"list_available_metrics", "get_latest", "get_series", "get_stats", "get_correlation", "compare_periods",
                          "get_workouts_summary", "list_workouts", "get_sleep_summary", "get_activity_rings"}
    for spec in tool_specs():
        props = set(spec["parameters"]["properties"])
        assert spec["parameters"]["additionalProperties"] is False
        assert not props & {"sql", "query", "user_id", "user", "table", "where"}, spec["name"]
    import inspect

    import health_api.ai.tools as mod
    src = inspect.getsource(mod)
    assert "text(" not in src and "exec_driver_sql" not in src and ".execute(text" not in src


def test_validate_args_coerces_digits_only():
    spec = TOOLS["list_workouts"].params
    assert validate_args(spec, {"limit": "5"})["limit"] == 5


async def test_sleep_summary(engine):
    a = await make_user()
    async with session_maker()() as db:
        for n in range(3):
            night = datetime(2026, 3, 10, 21, tzinfo=UTC) + timedelta(days=n)
            for off, hrs, stage in ((0, 4, 3), (4, 1, 4), (5, 2, 5)):
                s = night + timedelta(hours=off)
                db.add(HealthSample(user_id=a.id, hk_uuid=uuid.uuid4(), type="HKCategoryTypeIdentifierSleepAnalysis", start_at=s,
                                    end_at=s + timedelta(hours=hrs), category_value=stage, source_name="Watch"))
        await db.commit()
        ok, res = await call(ToolContext(db=db, user=a, today=TODAY), "get_sleep_summary", {"from": "2026-03-01", "to": "2026-03-31"})
        assert ok and res["nights_with_data"] == 3 and res["avg"]["asleep_h"] == 7.0 and res["avg"]["deep_h"] == 1.0
        assert len(res["nights"]) == 3 and res["regularity"]["nights"] == 3
        ok, res = await call(ToolContext(db=db, user=a, today=TODAY), "get_series", {"type": "virtual:sleep_asleep_h", "from": "2026-03-01"})
        assert ok and res["count"] == 3 and res["points"][0]["value"] == 7.0
