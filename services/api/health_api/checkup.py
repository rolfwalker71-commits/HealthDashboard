"""Check-up: bereichsübergreifende, regelbasierte Auswertung der eigenen Gesundheitsdaten.

Der Check-up beantwortet «Was ist auffällig, und was hilft?» ohne KI-Anbieter: Er vergleicht je Messwert die letzten Tage mit dem
eigenen Normalbereich, prüft wenige allgemein bekannte Richtwerte, erkennt Muster über mehrere Bereiche (z. B. Ruhepuls hoch,
HRV tief, Schlaf kurz) und liefert Befunde mit Schweregrad, Belegen und Hilfestellungen (Schlüssel für feste Texte).
Der Coach (KI) bekommt dieselben Befunde als Werkzeug und formuliert sie persönlich; Zahlen stammen immer von hier.

Rein statistische Orientierung am eigenen Normalbereich, keine medizinische Beurteilung. Es werden nur nicht sensible Reihen
gelesen (kein Zyklus, keine Symptome, kein EKG, keine Routen)."""
from dataclasses import dataclass
from datetime import date, datetime, timedelta, UTC
from statistics import mean, pstdev

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from .aggregate import user_tz
from .catalog import types_by_id
from .insights import _allowed, today_of, training_load
from .models import HealthSample
from .routers.analysis import VIRTUAL, load_series
from .routers.sleep import load_nights
from .sharing import WORKOUT, Scope
from .sleep import regularity

Q = "HKQuantityTypeIdentifier"
C = "HKCategoryTypeIdentifier"
LOAD_DAYS = 130  # Verlauf je Messwert: jüngeres Fenster + Normalbereich davor
Z_LIMIT = 2.0  # wie bei den Trend-Mitteilungen (notify/watch.py)
AREAS = ["heart", "recovery", "respiratory", "sleep", "activity", "training", "body", "mobility", "hearing", "data"]
SEVERITY = {"positive": 0, "info": 1, "notice": 2, "attention": 3}


@dataclass(frozen=True)
class Metric:
    key: str
    type: str
    area: str
    stat: str = "avg"  # avg | sum (Summen: der heutige, unvollständige Tag zählt nicht)
    bad: str = "none"  # up | down | both | none: welche Richtung ungünstig ist
    window: int = 7  # Tage des jüngeren Fensters
    min_recent: int = 4
    min_base: int = 20
    min_rel: float = 0.02  # relative Mindestabweichung, damit kleine Schwankungen nicht auffallen


METRICS: list[Metric] = [
    Metric("resting_hr", f"{Q}RestingHeartRate", "heart", bad="up"),
    Metric("hrv", f"{Q}HeartRateVariabilitySDNN", "heart", bad="down"),
    Metric("walking_hr", f"{Q}WalkingHeartRateAverage", "heart", bad="up", min_rel=0.03),
    Metric("hr_recovery", f"{Q}HeartRateRecoveryOneMinute", "heart", bad="down", window=28, min_recent=2, min_base=4, min_rel=0.1),
    Metric("vo2max", f"{Q}VO2Max", "heart", bad="down", window=28, min_recent=1, min_base=4, min_rel=0.03),
    Metric("bp_systolic", f"{Q}BloodPressureSystolic", "heart", bad="up", window=14, min_recent=2, min_base=6, min_rel=0.04),
    Metric("bp_diastolic", f"{Q}BloodPressureDiastolic", "heart", bad="up", window=14, min_recent=2, min_base=6, min_rel=0.04),
    Metric("wrist_temp", f"{Q}AppleSleepingWristTemperature", "recovery", bad="both", min_rel=0.0),
    Metric("breathing_disturbances", f"{Q}AppleSleepingBreathingDisturbances", "sleep", bad="up", min_base=14, min_rel=0.1),
    Metric("spo2", f"{Q}OxygenSaturation", "respiratory", bad="down", min_recent=3, min_base=10, min_rel=0.01),
    Metric("resp_rate", f"{Q}RespiratoryRate", "respiratory", bad="up", min_rel=0.05),
    Metric("sleep_h", "virtual:sleep_asleep_h", "sleep", bad="down", min_rel=0.05),
    Metric("sleep_efficiency", "virtual:sleep_efficiency", "sleep", bad="down", min_rel=0.03),
    Metric("deep_sleep_h", "virtual:sleep_deep_h", "sleep", bad="down", min_rel=0.1),
    Metric("steps", f"{Q}StepCount", "activity", stat="sum", bad="down", min_rel=0.1),
    Metric("exercise_min", f"{Q}AppleExerciseTime", "activity", stat="sum", bad="down", min_rel=0.15),
    Metric("active_kcal", f"{Q}ActiveEnergyBurned", "activity", stat="sum", bad="down", min_rel=0.1),
    Metric("daylight_min", f"{Q}TimeInDaylight", "activity", stat="sum", bad="down", min_rel=0.2),
    Metric("weight", f"{Q}BodyMass", "body", window=14, min_recent=2, min_base=4, min_rel=0.015),
    Metric("body_fat", f"{Q}BodyFatPercentage", "body", bad="up", window=28, min_recent=2, min_base=4, min_rel=0.04),
    Metric("walking_speed", f"{Q}WalkingSpeed", "mobility", bad="down", window=14, min_recent=3, min_base=10, min_rel=0.05),
    Metric("step_length", f"{Q}WalkingStepLength", "mobility", bad="down", window=14, min_recent=3, min_base=10, min_rel=0.04),
    Metric("asymmetry", f"{Q}WalkingAsymmetryPercentage", "mobility", bad="up", window=14, min_recent=3, min_base=10, min_rel=0.2),
    Metric("double_support", f"{Q}WalkingDoubleSupportPercentage", "mobility", bad="up", window=14, min_recent=3, min_base=10, min_rel=0.05),
    Metric("steadiness", f"{Q}AppleWalkingSteadiness", "mobility", bad="down", window=28, min_recent=1, min_base=3, min_rel=0.08),
    Metric("headphone_db", f"{Q}HeadphoneAudioExposure", "hearing", bad="up", min_rel=0.03),
]
BY_KEY = {m.key: m for m in METRICS}
# Messwerte, deren Ausbleiben auffällt (Uhr nicht getragen, Synchronisation fehlt)
GAP_KEYS = ["steps", "resting_hr", "sleep_h"]
# Ereignisse (Kategorie-Samples, letzte 30 Tage): (Typ, ab Anzahl, Schweregrad)
EVENTS = [
    (f"{C}IrregularHeartRhythmEvent", 1, "attention"),
    (f"{C}HighHeartRateEvent", 3, "notice"),
    (f"{C}LowHeartRateEvent", 3, "notice"),
]

ADVICE = {  # Schlüssel → englischer Hinweis für den Coach; die Weboberfläche hat die festen Texte (de/en)
    "easy_day": "Plan an easy day or a rest day and keep intensity low until the values settle.",
    "recovery_focus": "Prioritise recovery: enough sleep, fluids, light movement instead of hard training.",
    "sleep_regular": "Go to bed and get up at similar times; keep the evening calm and screens dimmed.",
    "sleep_more": "Aim for 7-9 hours in bed this week; move bedtime 20-30 minutes earlier.",
    "move_more": "Add short walks spread over the day; a 10-minute walk after meals is an easy start.",
    "move_regular": "Build a steady routine of about 150 minutes of moderate movement per week, in small steps.",
    "rest_day": "Take at least one full rest day per week so the body can adapt.",
    "keep_going": "Keep up what works; no change needed.",
    "watch_symptoms": "Watch for symptoms such as fever, cough or unusual fatigue and rest if they appear.",
    "see_doctor": "Discuss this with a doctor, especially if it persists or comes with symptoms.",
    "check_device": "Check that the watch is worn and synced; otherwise this evaluation lacks data.",
    "strength_balance": "Add light strength and balance exercises two to three times a week.",
    "protect_hearing": "Lower the volume and take listening breaks; around 60 percent volume is a good rule.",
    "measure_again": "Measure again under calm conditions on a few days before drawing conclusions.",
    "weight_check": "Check whether the change is intended; track weight weekly at the same time of day.",
}


def metric_name(type_id: str, lang: str) -> str:
    """Anzeigename eines Messwerts in der Sprache der Person (Katalog oder abgeleitete Reihe)."""
    spec = VIRTUAL.get(type_id) or types_by_id().get(type_id) or {}
    return (spec.get("name") or {}).get(lang) or type_id


def _r(v: float | None, n: int = 1) -> float | None:
    return None if v is None else round(v, n)


def _display(type_id: str, v: float) -> float:
    """Anteile (HealthKit-Einheit «percent» = 0..1) als Prozent zeigen."""
    return v * 100 if (types_by_id().get(type_id) or {}).get("unit") == "percent" else v


def _unit(type_id: str) -> str | None:
    u = VIRTUAL[type_id]["unit"] if type_id in VIRTUAL else (types_by_id().get(type_id) or {}).get("unit")
    return "%" if u == "percent" else u


@dataclass
class Series:
    metric: Metric
    daily: dict[date, float]
    end: date  # letzter vollständiger Tag

    def recent(self) -> list[float]:
        lo = self.end - timedelta(days=self.metric.window - 1)
        return [v for d, v in self.daily.items() if lo <= d <= self.end]

    def base(self) -> list[float]:
        lo = self.end - timedelta(days=self.metric.window - 1)
        return [v for d, v in self.daily.items() if d < lo]

    def enough(self) -> bool:
        return len(self.recent()) >= self.metric.min_recent and len(self.base()) >= self.metric.min_base

    def latest(self) -> tuple[date, float] | None:
        days = [d for d in self.daily if d <= self.end]
        return (max(days), self.daily[max(days)]) if days else None


def _finding(fid: str, area: str, kind: str, severity: str, metrics: list[str], evidence: dict | None = None,
             advice: list[str] | None = None, see_doctor: bool = False) -> dict:
    return dict(id=fid, area=area, kind=kind, severity=severity, metrics=metrics, evidence=evidence or {},
                advice=advice or [], see_doctor=see_doctor)


def _trend(s: Series) -> dict | None:
    m = s.metric
    if not s.enough():
        return None
    recent, base = s.recent(), s.base()
    mu, sd, cur = mean(base), pstdev(base), mean(recent)
    dev = cur - mu
    if sd <= 0 or abs(dev / sd) <= Z_LIMIT or abs(dev) < m.min_rel * abs(mu):
        return None
    up = dev > 0
    direction = "up" if up else "down"
    adverse = m.bad == "both" or (m.bad == "up" and up) or (m.bad == "down" and not up)
    favorable = m.bad in ("up", "down") and not adverse
    severity = "notice" if adverse else ("positive" if favorable else "info")
    evidence = dict(window_days=m.window, recent=_r(_display(m.type, cur), 2), baseline=_r(_display(m.type, mu), 2),
                    delta_pct=_r(dev / mu * 100, 1) if mu else None, z=_r(dev / sd, 1), direction=direction, unit=_unit(m.type))
    return _finding(f"trend:{m.key}", m.area, "trend_" + ("adverse" if adverse else "favorable" if favorable else "change"),
                    severity, [m.key], evidence, advice_for(m.key, adverse, favorable))


def advice_for(key: str, adverse: bool, favorable: bool) -> list[str]:
    if favorable:
        return ["keep_going"]
    if not adverse:
        return ["weight_check"] if key == "weight" else []
    return {
        "resting_hr": ["easy_day", "sleep_more"], "hrv": ["recovery_focus", "sleep_more"], "walking_hr": ["easy_day"],
        "hr_recovery": ["recovery_focus"], "vo2max": ["move_regular"], "bp_systolic": ["measure_again", "see_doctor"],
        "bp_diastolic": ["measure_again", "see_doctor"], "wrist_temp": ["watch_symptoms", "recovery_focus"],
        "breathing_disturbances": ["sleep_regular", "see_doctor"], "spo2": ["measure_again", "see_doctor"],
        "resp_rate": ["watch_symptoms", "recovery_focus"], "sleep_h": ["sleep_more", "sleep_regular"],
        "sleep_efficiency": ["sleep_regular"], "deep_sleep_h": ["sleep_regular", "recovery_focus"],
        "steps": ["move_more"], "exercise_min": ["move_regular"], "active_kcal": ["move_more"], "daylight_min": ["move_more"],
        "body_fat": ["move_regular"], "walking_speed": ["strength_balance", "see_doctor"], "step_length": ["strength_balance"],
        "asymmetry": ["strength_balance"], "double_support": ["strength_balance"], "steadiness": ["strength_balance", "see_doctor"],
        "headphone_db": ["protect_hearing"],
    }.get(key, [])


def _reference(s: dict[str, Series], load: dict | None) -> list[dict]:
    """Wenige allgemein bekannte Richtwerte (Erwachsene). Orientierung, keine Diagnose; bei Auffälligkeit der Hinweis auf Abklärung."""
    out: list[dict] = []

    def mean_of(key: str, n_min: int = 3) -> float | None:
        ser = s.get(key)
        if ser is None:
            return None
        vals = ser.recent()
        return mean(vals) if len(vals) >= n_min else None

    def ev(key: str, value: float, **extra) -> dict:
        m = BY_KEY[key]
        return dict(window_days=m.window, value=_r(_display(m.type, value), 1), unit=_unit(m.type), **extra)

    if (v := mean_of("spo2")) is not None and v < 0.94:
        sev = "attention" if v < 0.92 else "notice"
        out.append(_finding("ref:spo2", "respiratory", "reference_low", sev, ["spo2"], ev("spo2", v, threshold=94),
                            ["measure_again", "see_doctor"], see_doctor=sev == "attention"))
    if (v := mean_of("resting_hr")) is not None and v > 100:
        out.append(_finding("ref:resting_hr", "heart", "reference_high", "attention", ["resting_hr"], ev("resting_hr", v, threshold=100),
                            ["see_doctor", "easy_day"], see_doctor=True))
    sys_, dia = mean_of("bp_systolic", 2), mean_of("bp_diastolic", 2)
    if (sys_ is not None and sys_ >= 140) or (dia is not None and dia >= 90):
        sev = "attention" if (sys_ or 0) >= 180 or (dia or 0) >= 120 else "notice"
        out.append(_finding("ref:blood_pressure", "heart", "reference_high", sev, ["bp_systolic", "bp_diastolic"],
                            dict(window_days=BY_KEY["bp_systolic"].window, systolic=_r(sys_, 0), diastolic=_r(dia, 0), unit="mmHg",
                                 threshold="140/90"), ["measure_again", "see_doctor"], see_doctor=True))
    if (v := mean_of("resp_rate")) is not None and v > 20:
        out.append(_finding("ref:resp_rate", "respiratory", "reference_high", "notice", ["resp_rate"], ev("resp_rate", v, threshold=20),
                            ["watch_symptoms", "recovery_focus"]))
    if (v := mean_of("sleep_h")) is not None and v < 6:
        out.append(_finding("ref:sleep_short", "sleep", "reference_low", "attention" if v < 5 else "notice", ["sleep_h"],
                            ev("sleep_h", v, threshold=6), ["sleep_more", "sleep_regular"]))
    if (v := mean_of("steps", 5)) is not None and v < 5000:
        out.append(_finding("ref:steps_low", "activity", "reference_low", "notice", ["steps"], ev("steps", v, threshold=5000),
                            ["move_more"]))
    if (v := mean_of("walking_speed")) is not None and v < 1.0:
        out.append(_finding("ref:walking_speed", "mobility", "reference_low", "attention" if v < 0.8 else "notice", ["walking_speed"],
                            ev("walking_speed", v, threshold=1.0), ["strength_balance", "see_doctor"], see_doctor=v < 0.8))
    if (ser := s.get("steadiness")) and (last := ser.latest()) and last[1] < 0.4:
        out.append(_finding("ref:steadiness", "mobility", "reference_low", "attention" if last[1] < 0.2 else "notice", ["steadiness"],
                            dict(value=_r(last[1] * 100, 0), unit="%", threshold=40, day=last[0].isoformat()),
                            ["strength_balance", "see_doctor"], see_doctor=last[1] < 0.2))
    if (v := mean_of("headphone_db")) is not None and v >= 80:
        out.append(_finding("ref:headphone", "hearing", "reference_high", "notice", ["headphone_db"], ev("headphone_db", v, threshold=80),
                            ["protect_hearing"]))
    if load:
        ratio, rest = load.get("ratio"), load.get("rest_days_7d")
        if ratio is not None and ratio > 1.3:
            out.append(_finding("ref:training_load", "training", "load_high", "attention" if ratio > 1.5 else "notice", [],
                                dict(ratio=ratio, acute=load["acute_load"], chronic=load["chronic_load"], threshold=1.3),
                                ["easy_day", "rest_day"]))
        elif ratio is not None and 0.8 <= ratio <= 1.3 and load["acute_load"] > 0:
            out.append(_finding("ref:training_balanced", "training", "load_balanced", "positive", [],
                                dict(ratio=ratio, acute=load["acute_load"], chronic=load["chronic_load"]), ["keep_going"]))
        if rest == 0 and (load.get("acute_load") or 0) > 0:
            out.append(_finding("ref:no_rest_day", "training", "no_rest_day", "notice", [], dict(rest_days_7d=0), ["rest_day"]))
    return out


def _patterns(trends: dict[str, dict], load: dict | None) -> list[dict]:
    """Muster über mehrere Bereiche: mehrere ungünstige Entwicklungen gleichzeitig wiegen schwerer als jede einzeln."""
    adverse = {k: f for k, f in trends.items() if f["severity"] == "notice"}
    out: list[dict] = []
    strain_keys = [k for k in ("resting_hr", "hrv", "resp_rate", "wrist_temp", "sleep_h", "sleep_efficiency") if k in adverse]
    if len(strain_keys) >= 2:
        high_load = bool(load and (load.get("ratio") or 0) > 1.3)
        illness = [k for k in ("resp_rate", "wrist_temp") if k in adverse]
        advice = ["recovery_focus", "easy_day"] + (["watch_symptoms"] if illness else []) + (["sleep_more"] if "sleep_h" in adverse else [])
        out.append(_finding("pattern:recovery_strain", "recovery", "pattern", "attention" if len(strain_keys) >= 3 else "notice",
                            strain_keys, dict(count=len(strain_keys), high_training_load=high_load, possible_illness=bool(illness)),
                            advice, see_doctor=False))
    good = [k for k in ("resting_hr", "hrv", "vo2max", "hr_recovery") if k in trends and trends[k]["severity"] == "positive"]
    if len(good) >= 2:
        out.append(_finding("pattern:fitness_gain", "heart", "pattern", "positive", good, dict(count=len(good)), ["keep_going"]))
    return out


async def _events(db: AsyncSession, scope: Scope, now: datetime) -> list[dict]:
    if not scope.allows("heart"):
        return []
    since = now - timedelta(days=30)
    rows = await db.execute(select(HealthSample.type, func.count()).where(
        HealthSample.user_id == scope.user.id, HealthSample.type.in_([e[0] for e in EVENTS]), HealthSample.start_at >= since,
    ).group_by(HealthSample.type))
    counts = dict(rows.all())
    out = []
    for type_id, n_min, sev in EVENTS:
        n = counts.get(type_id, 0)
        if n >= n_min:
            name = type_id.removeprefix(C).removesuffix("Event")
            out.append(_finding(f"event:{name}", "heart", "event", sev, [], dict(count=n, window_days=30, event=name),
                                ["see_doctor"] if sev == "attention" else ["watch_symptoms"], see_doctor=sev == "attention"))
    return out


async def _sleep_regularity(db: AsyncSession, scope: Scope, today: date) -> dict | None:
    if not scope.allows("sleep"):
        return None
    nights = await load_nights(db, scope.user, today - timedelta(days=21), today)
    reg = regularity(nights, user_tz(scope.user), last=14)
    bed, wake = reg.get("bedtime_sd_min"), reg.get("wake_sd_min")
    if bed is None or wake is None or max(bed, wake) < 75:
        return None
    return _finding("ref:sleep_irregular", "sleep", "irregular", "notice", ["sleep_h"],
                    dict(bedtime_sd_min=round(bed), wake_sd_min=round(wake), nights=reg["nights"], threshold=75), ["sleep_regular"])


def _gaps(series: dict[str, Series], today: date) -> list[dict]:
    out = []
    for key in GAP_KEYS:
        ser = series.get(key)
        if ser is None:
            continue
        days = sorted(d for d in ser.daily if d <= today)
        recent_n = sum(1 for d in days if today - timedelta(days=4) <= d)
        earlier_n = sum(1 for d in days if today - timedelta(days=64) <= d < today - timedelta(days=4))
        if earlier_n >= 10 and recent_n == 0:
            out.append(_finding(f"gap:{key}", "data", "data_gap", "info", [key], dict(last_day=days[-1].isoformat(),
                                days_without=(today - days[-1]).days), ["check_device"]))
    return out


def localize_checkup(res: dict, lang: str, findings: list[dict] | None = None) -> dict:
    """Befunde für KI und Coach-Werkzeug: Messwertnamen statt Kürzel, Hilfen als englische Hinweise (die KI formuliert in der Sprache der Person).
    Die Kennungen (`types`) bleiben erhalten, damit der Coach Reihen gezielt abfragen kann."""
    out = []
    for f in (res["findings"] if findings is None else findings):
        g = dict(f)
        g["metrics"] = [metric_name(BY_KEY[k].type, lang) for k in f["metrics"] if k in BY_KEY]
        g["advice"] = [dict(key=k, hint=ADVICE[k]) for k in f["advice"] if k in ADVICE]
        if f["id"].startswith("gap:") and f["id"].split(":", 1)[1] in BY_KEY:
            g["evidence"] = {**f["evidence"], "metric": metric_name(BY_KEY[f["id"].split(":", 1)[1]].type, lang)}
        out.append(g)
    return {**{k: v for k, v in res.items() if k != "note"}, "findings": out}


async def build_checkup(db: AsyncSession, scope: Scope, today: date | None = None) -> dict:
    """Befunde über alle nicht sensiblen Bereiche. Fehlende Daten sind fehlend, nicht null; Bereiche ohne Daten werden nicht bewertet."""
    user = scope.user
    today = today or today_of(user)
    series: dict[str, Series] = {}
    for m in METRICS:
        if not _allowed(scope, m.type):
            continue
        end = today - timedelta(days=1) if m.stat == "sum" else today
        daily = await load_series(db, user, m.type, today - timedelta(days=LOAD_DAYS), end, "day", m.stat)
        if daily:
            series[m.key] = Series(m, daily, end)
    load = await training_load(db, scope, 8) if scope.allows(WORKOUT) else None
    if load and not any(w["count"] for w in load["weeks"]):
        load = None

    trends = {f["metrics"][0]: f for s in series.values() if (f := _trend(s))}
    findings = list(trends.values()) + _reference(series, load) + _patterns(trends, load) + _gaps(series, today)
    findings += await _events(db, scope, datetime.now(UTC))
    if (irr := await _sleep_regularity(db, scope, today)) is not None:
        findings.append(irr)
    # Doppelmeldungen: Eine Richtwert-Auffälligkeit ersetzt die schwächere Trendmeldung desselben Messwerts.
    ref_keys = {k for f in findings if f["id"].startswith("ref:") for k in f["metrics"]}
    findings = [f for f in findings if not (f["id"].startswith("trend:") and f["metrics"][0] in ref_keys and f["severity"] == "notice")]
    for f in findings:
        f["types"] = [BY_KEY[k].type for k in f["metrics"] if k in BY_KEY]  # für Namen und Abfragen über den Katalog
    order = {a: i for i, a in enumerate(AREAS)}
    findings.sort(key=lambda f: (-SEVERITY[f["severity"]], order.get(f["area"], 99), f["id"]))

    areas = []
    for a in AREAS:
        in_area = [m for m in METRICS if m.area == a]
        checked = [m for m in in_area if m.key in series and series[m.key].enough()]
        worst = max((SEVERITY[f["severity"]] for f in findings if f["area"] == a and f["severity"] != "positive"), default=None)
        if a == "training":
            status = "no_data" if load is None else ("ok" if worst is None else "attention" if worst >= 3 else "notice")
        elif a == "data":
            continue
        elif not checked and worst is None:
            status = "no_data"
        else:
            status = "ok" if worst is None else "attention" if worst >= 3 else "notice" if worst == 2 else "ok"
        areas.append(dict(area=a, status=status, metrics_checked=len(checked)))
    return dict(date=today.isoformat(), findings=findings, areas=areas,
                coverage=dict(metrics_total=len(METRICS), metrics_with_data=len(series),
                              metrics_evaluated=sum(1 for s in series.values() if s.enough())),
                note="statistical_only")
