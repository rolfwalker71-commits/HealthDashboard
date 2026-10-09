from datetime import UTC, datetime, timedelta

from health_api.geo import Pt, haversine, process_route
from health_api.stats import correlation_p_value, describe, linear_trend, pearson, spearman


def test_describe_and_empty():
    d = describe([1, 2, 3, 4, 10])
    assert d["n"] == 5 and d["mean"] == 4 and d["median"] == 3 and d["sum"] == 20 and d["min"] == 1 and d["max"] == 10
    assert describe([])["mean"] is None


def test_pearson_spearman_known_values():
    x = [1, 2, 3, 4, 5]
    assert pearson(x, [2, 4, 6, 8, 10]) == 1.0 or abs(pearson(x, [2, 4, 6, 8, 10]) - 1) < 1e-12
    assert abs(pearson(x, [5, 4, 3, 2, 1]) + 1) < 1e-12
    assert pearson(x, [3, 3, 3, 3, 3]) is None  # keine Streuung
    # monotone, aber nicht lineare Beziehung: Spearman = 1, Pearson < 1
    y = [1, 4, 9, 16, 25]
    assert abs(spearman(x, y) - 1) < 1e-12 and pearson(x, y) < 1
    assert abs(spearman([1, 2, 2, 3], [1, 2, 2, 3]) - 1) < 1e-12  # Rangbindungen


def test_p_value_matches_reference():
    # r = 0.5, n = 10 -> t = 1.633, df = 8 -> zweiseitiger p-Wert ≈ 0.1411
    assert abs(correlation_p_value(0.5, 10) - 0.1411) < 5e-4
    # r = 0.8, n = 12 -> p ≈ 0.0017
    assert abs(correlation_p_value(0.8, 12) - 0.0017) < 3e-4
    assert correlation_p_value(0.3, 3) is None


def test_linear_trend():
    t = linear_trend([1, 2, 3, 4, 5])
    assert abs(t["slope"] - 1) < 1e-12 and abs(t["change"] - 4) < 1e-12 and abs(t["r2"] - 1) < 1e-12
    gap = linear_trend([1, None, 3, None, 5])  # fehlende Werte werden ausgelassen
    assert abs(gap["slope"] - 1) < 1e-12
    assert linear_trend([1, 2])["slope"] is None


def test_haversine():
    assert abs(haversine(0, 0, 1, 0) - 111_195) < 100
    assert haversine(47.0, 8.0, 47.0, 8.0) == 0


def _route(km=2.5, seconds_per_100m=30):
    n = int(km * 10) + 1  # alle 100 m ein Punkt, nach Norden
    t0 = datetime(2026, 5, 1, 7, 0, tzinfo=UTC)
    deg = 100 / 111_195
    return [Pt(t=t0 + timedelta(seconds=i * seconds_per_100m), lat=47 + i * deg, lon=8, alt=400 + (i % 5) * 4 if i < 12 else 450, speed=None) for i in range(n)]


def test_process_route_distance_splits_and_profile():
    hr = [(datetime(2026, 5, 1, 7, 0, tzinfo=UTC) + timedelta(seconds=s), 140 + s / 30) for s in range(0, 760, 10)]
    r = process_route(_route(), max_points=100, hr=hr)
    assert abs(r["distance_m"] - 2500) < 5
    assert [s["km"] for s in r["splits"]] == [1, 2]
    assert abs(r["splits"][0]["pace_s_per_km"] - 300) < 5  # 30 s je 100 m = 5:00 min/km
    assert r["splits"][0]["avg_hr"] is not None
    assert r["bounds"][1] == 47 and r["bounds"][0] == r["bounds"][2] == 8
    assert r["ascent_m"] > 0
    prof = r["profile"]
    assert prof[0]["d"] == 0 and abs(prof[-1]["d"] - 2500) < 5
    assert abs(prof[5]["speed"] - 100 / 30) < 0.2  # aus Zeit/Weg berechnet, da keine Sensorgeschwindigkeit
    assert prof[5]["hr"] is not None


def test_process_route_downsamples_and_handles_empty():
    assert process_route([])["distance_m"] == 0
    big = _route(km=50)
    r = process_route(big, max_points=100)
    assert len(r["profile"]) <= 101 and abs(r["distance_m"] - 50_000) < 50
