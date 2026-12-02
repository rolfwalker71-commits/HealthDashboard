"""Schlafanalyse aus HealthKit-Schlafkategorien.

Werte: 0 imBett, 1 schläft (unspezifisch), 2 wach, 3 Kernschlaf, 4 Tiefschlaf, 5 REM.
Überlappende Intervalle verschiedener Quellen werden NICHT doppelt gezählt: pro Sitzung zählt eine
primäre Quelle (bevorzugt mit Schlafphasen), innerhalb dieser Quelle wird die Zeitachse aufgelöst
(höhere Priorität gewinnt bei Überlappung)."""
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from statistics import pstdev
from zoneinfo import ZoneInfo

from .models import as_utc

IN_BED, UNSPEC, AWAKE, CORE, DEEP, REM = 0, 1, 2, 3, 4, 5
ASLEEP = {UNSPEC, CORE, DEEP, REM}
PRIORITY = {DEEP: 5, REM: 5, CORE: 4, UNSPEC: 3, AWAKE: 2, IN_BED: 1}
SESSION_GAP = timedelta(hours=2)


@dataclass(frozen=True)
class Iv:
    start: datetime
    end: datetime
    value: int
    source: str
    origin: str = "apple_health"


def _resolve(intervals: list[Iv]) -> list[tuple[datetime, datetime, int]]:
    """Löst Überlappungen innerhalb einer Quelle auf: an jeder Stelle gewinnt die höchste Priorität."""
    cuts = sorted({t for i in intervals for t in (i.start, i.end)})
    segs: list[tuple[datetime, datetime, int]] = []
    for a, b in zip(cuts, cuts[1:], strict=False):
        cover = [i.value for i in intervals if i.start <= a and i.end >= b]
        if not cover:
            continue
        v = max(cover, key=lambda x: PRIORITY[x])
        if segs and segs[-1][2] == v and segs[-1][1] == a:
            segs[-1] = (segs[-1][0], b, v)
        else:
            segs.append((a, b, v))
    return segs


def sessionize(intervals: list[Iv]) -> list[list[Iv]]:
    sessions: list[list[Iv]] = []
    cur_end: datetime | None = None
    for iv in sorted(intervals, key=lambda i: i.start):
        if cur_end is None or iv.start - cur_end > SESSION_GAP:
            sessions.append([iv])
            cur_end = iv.end
        else:
            sessions[-1].append(iv)
            cur_end = max(cur_end, iv.end)
    return sessions


def analyze_session(session: list[Iv]) -> dict:
    by_src: dict[tuple[str, str], list[Iv]] = defaultdict(list)
    for iv in session:
        by_src[(iv.source, iv.origin)].append(iv)

    def score(src: tuple[str, str]) -> tuple[int, float]:
        segs = _resolve(by_src[src])
        staged = any(v in (CORE, DEEP, REM) for _, _, v in segs)
        asleep = sum((b - a).total_seconds() for a, b, v in segs if v in ASLEEP)
        return (1 if staged else 0, asleep)

    primary = max(by_src, key=score)
    segs = _resolve(by_src[primary])
    dur: dict[int, float] = defaultdict(float)
    for a, b, v in segs:
        dur[v] += (b - a).total_seconds()
    asleep_segs = [(a, b) for a, b, v in segs if v in ASLEEP]
    bed_ivs = [iv for iv in session if iv.value == IN_BED] or []
    first = min(iv.start for iv in session)
    last = max(iv.end for iv in session)
    bed_start = min([iv.start for iv in bed_ivs] + [segs[0][0]]) if bed_ivs else segs[0][0]
    bed_end = max([iv.end for iv in bed_ivs] + [segs[-1][1]]) if bed_ivs else segs[-1][1]
    in_bed = (bed_end - bed_start).total_seconds()
    asleep = sum(dur[v] for v in ASLEEP)
    sleep_start = asleep_segs[0][0] if asleep_segs else None
    wake = asleep_segs[-1][1] if asleep_segs else None
    return dict(
        source=primary[0], origins=[primary[1]], start=first, end=last, bed_start=bed_start, bed_end=bed_end, sleep_start=sleep_start, wake=wake,
        in_bed_s=in_bed, asleep_s=asleep, awake_s=dur[AWAKE], core_s=dur[CORE], deep_s=dur[DEEP], rem_s=dur[REM],
        unspecified_s=dur[UNSPEC], efficiency=(asleep / in_bed if in_bed > 0 and asleep > 0 else None),
        segments=[dict(start=a, end=b, stage=v) for a, b, v in segs],
    )


def analyze_nights(intervals: list[Iv], tz: ZoneInfo) -> list[dict]:
    """Eine Zeile pro Kalendertag (Tag des Aufwachens). Die längste Sitzung ist die Nacht, weitere sind Nickerchen."""
    ivs = [Iv(as_utc(i.start), as_utc(i.end), i.value, i.source, i.origin) for i in intervals if as_utc(i.end) > as_utc(i.start)]
    per_day: dict[date, list[dict]] = defaultdict(list)
    for s in sessionize(ivs):
        a = analyze_session(s)
        if a["asleep_s"] <= 0 and a["in_bed_s"] <= 0:
            continue
        per_day[a["end"].astimezone(tz).date()].append(a)
    nights = []
    for d in sorted(per_day):
        sessions = sorted(per_day[d], key=lambda a: (a["asleep_s"], a["in_bed_s"]), reverse=True)
        main = dict(sessions[0])
        main["date"] = d
        main["nap_s"] = sum(s["asleep_s"] for s in sessions[1:])
        nights.append(main)
    return nights


def _minutes_since_noon(dt: datetime, tz: ZoneInfo) -> float:
    local = dt.astimezone(tz)
    m = local.hour * 60 + local.minute + local.second / 60
    return m - 12 * 60 if m >= 12 * 60 else m + 12 * 60


def regularity(nights: list[dict], tz: ZoneInfo, last: int = 14) -> dict:
    """Schlafregelmässigkeit: Streuung von Einschlaf- und Aufwachzeit (Minuten) der letzten Nächte.
    Punktzahl: 0 min Streuung = 100, ab 90 min = 0."""
    use = [n for n in nights if n.get("sleep_start") and n.get("wake")][-last:]
    if len(use) < 3:
        return dict(nights=len(use), bedtime_sd_min=None, wake_sd_min=None, score=None)
    bed = pstdev([_minutes_since_noon(n["sleep_start"], tz) for n in use])
    wake = pstdev([_minutes_since_noon(n["wake"], tz) for n in use])
    avg = (bed + wake) / 2
    return dict(nights=len(use), bedtime_sd_min=round(bed, 1), wake_sd_min=round(wake, 1),
                score=round(max(0.0, 100 - avg * 100 / 90), 1))


