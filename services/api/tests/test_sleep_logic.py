from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from health_api.sleep import AWAKE, CORE, DEEP, IN_BED, REM, UNSPEC, Iv, analyze_nights, regularity

TZ = ZoneInfo("Europe/Zurich")


def at(day, h, m=0):
    return datetime(2026, 3, day, h, m, tzinfo=TZ).astimezone(UTC)


def night(day=2):
    """Watch: 23:00–07:00 mit Phasen; iPhone: überlappende «schläft»-Meldung 23:10–06:50."""
    d0 = day - 1
    return [
        Iv(at(d0, 23), at(day, 7), IN_BED, "Watch"),
        Iv(at(d0, 23, 10), at(day, 0, 40), CORE, "Watch"),
        Iv(at(day, 0, 40), at(day, 2, 0), DEEP, "Watch"),
        Iv(at(day, 2, 0), at(day, 2, 30), AWAKE, "Watch"),
        Iv(at(day, 2, 30), at(day, 4, 30), REM, "Watch"),
        Iv(at(day, 4, 30), at(day, 6, 50), CORE, "Watch"),
        Iv(at(d0, 23, 10), at(day, 6, 50), UNSPEC, "iPhone"),  # überlappt, darf nicht addiert werden
    ]


def test_overlapping_sources_are_not_double_counted():
    ns = analyze_nights(night(), TZ)
    assert len(ns) == 1
    n = ns[0]
    assert n["date"].isoformat() == "2026-03-02" and n["source"] == "Watch"
    assert n["deep_s"] == 80 * 60 and n["rem_s"] == 120 * 60 and n["awake_s"] == 30 * 60
    assert n["core_s"] == (90 + 140) * 60
    assert n["asleep_s"] == n["core_s"] + n["deep_s"] + n["rem_s"]  # = 7 h 10 min, nicht 14 h
    assert n["in_bed_s"] == 8 * 3600
    assert abs(n["efficiency"] - n["asleep_s"] / (8 * 3600)) < 1e-9
    assert n["sleep_start"] == at(1, 23, 10) and n["wake"] == at(2, 6, 50)


def test_phone_only_night_uses_unspecified():
    ns = analyze_nights([Iv(at(1, 23), at(2, 6), UNSPEC, "iPhone")], TZ)
    assert ns[0]["asleep_s"] == 7 * 3600 and ns[0]["unspecified_s"] == 7 * 3600


def test_nap_is_separate_from_night():
    ivs = night() + [Iv(at(2, 14), at(2, 14, 40), UNSPEC, "Watch")]
    n = analyze_nights(ivs, TZ)[0]
    assert n["nap_s"] == 40 * 60 and n["asleep_s"] > 7 * 3600 - 1


def test_two_nights_and_day_assignment_by_wakeup():
    ns = analyze_nights(night(2) + night(3), TZ)
    assert [n["date"].day for n in ns] == [2, 3]


def test_overlap_within_one_source_prefers_higher_priority():
    ivs = [Iv(at(1, 23), at(2, 7), UNSPEC, "A"), Iv(at(2, 1), at(2, 3), DEEP, "A")]
    n = analyze_nights(ivs, TZ)[0]
    assert n["deep_s"] == 2 * 3600 and n["unspecified_s"] == 6 * 3600 and n["asleep_s"] == 8 * 3600


def test_regularity_score():
    steady = analyze_nights([iv for d in range(2, 9) for iv in night(d)], TZ)
    r = regularity(steady, TZ)
    assert r["nights"] == 7 and r["score"] == 100 and r["bedtime_sd_min"] == 0
    shifted = []
    for d in range(2, 9):
        off = timedelta(minutes=(d % 3) * 60)  # stark schwankend
        shifted += [Iv(a.start + off, a.end + off, a.value, a.source) for a in night(d)]
    r2 = regularity(analyze_nights(shifted, TZ), TZ)
    assert r2["score"] < 60
    assert regularity(steady[:2], TZ)["score"] is None  # zu wenig Nächte
