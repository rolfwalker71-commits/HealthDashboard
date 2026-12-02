"""CSV (Semikolon, UTF-8 mit BOM, Datum dd.MM.yyyy) und JSON eines Berichts."""
import csv
import io
import json
from datetime import date

from ..origin import source_names
from .fmt import fmt_date, fmt_dt, lang_of, tz_of
from .texts import sport_label, tr


def _n(v: float | None) -> str:
    """Zahlen im CSV ohne Tausendertrenner, Dezimalpunkt (maschinenlesbar, Excel-tauglich)."""
    if v is None:
        return ""
    return f"{round(float(v), 4):.4f}".rstrip("0").rstrip(".") or "0"


def render_csv(report, user, lang: str | None = None) -> bytes:
    lang = lang or lang_of(user)
    tz = tz_of(user)
    t = lambda k: tr(lang, k)  # noqa: E731
    data = report.data
    m = data["metrics"]
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=";", lineterminator="\r\n")
    ps, pe = date.fromisoformat(data["period"]["start"]), date.fromisoformat(data["period"]["end"])
    w.writerow([t("csv.report"), report.title])
    w.writerow([t("csv.user"), user.display_name])
    w.writerow([t("csv.period"), f"{fmt_date(ps)} - {fmt_date(pe)}"])
    w.writerow([t("csv.asof"), fmt_dt(report.data_as_of, tz) if report.data_as_of else t("asof.none")])
    if data.get("sources"):
        w.writerow([t("footer.sources"), source_names(data["sources"])])
    w.writerow([])
    w.writerow([t("section.summary")])
    w.writerow([t("col.metric"), t("col.value"), t("col.unit"), t("col.days"), t("col.missing")])
    rows = [
        ("sum.steps_total", m["steps"]["total"], "u.steps", m["steps"]), ("sum.steps_avg", m["steps"]["avg_per_day"], "u.steps", m["steps"]),
        ("sum.energy_total", m["active_energy"]["total"], "u.kcal", m["active_energy"]),
        ("sum.energy_avg", m["active_energy"]["avg_per_day"], "u.kcal", m["active_energy"]),
        ("sum.rhr", m["resting_hr"]["mean"], "u.bpm", m["resting_hr"]), ("sum.hrv", m["hrv"]["mean"], "u.ms", m["hrv"]),
        ("sum.weight_last", m["weight"]["last"], "u.kg", m["weight"]), ("sum.weight_change", m["weight"]["change"], "u.kg", m["weight"]),
        ("sum.sleep_avg", m["sleep"]["avg_asleep_h"], "u.h", m["sleep"]), ("sum.sleep_eff", m["sleep"]["avg_efficiency"], "", m["sleep"]),
        ("sum.sleep_reg", m["sleep"]["regularity"], "", m["sleep"]),
    ]
    for key, val, unit, blk in rows:
        w.writerow([t(key), _n(val), t(unit) if unit else "", blk["days_with_data"], blk["missing_days"]])
    w.writerow([])
    w.writerow([t("section.trends")])
    w.writerow([t("col.metric"), t("col.value"), t("col.previous"), t("col.change") + " %"])
    for x in data["trends"]:
        w.writerow([t("m." + x["metric"]), _n(x["current"]), _n(x["previous"]), _n(x["change_pct"])])
    w.writerow([])
    w.writerow([t("section.workouts")])
    w.writerow([t("col.sport"), t("col.count"), t("col.distance") + " km", t("col.duration") + " min", t("col.energy") + " kcal"])
    for s in m["workouts"]["by_sport"]:
        w.writerow([sport_label(lang, s["activity"]), s["count"], _n(s["distance_km"]), _n(s["duration_min"]), _n(s["energy_kcal"])])
    w.writerow([])
    w.writerow([t("csv.daily")])
    cols = [("steps", "m.steps"), ("active_energy", "m.active_energy"), ("resting_hr", "m.resting_hr"), ("hrv", "m.hrv"),
            ("weight", "m.weight"), ("sleep", "m.sleep")]
    w.writerow([t("col.date")] + [t(k) for _, k in cols])
    per = {key: {d: v for d, v in m[key]["daily"]} for key, _ in cols}  # Tage ohne Messung bleiben leer
    days = sorted({d for p in per.values() for d in p})
    for d in days:
        w.writerow([fmt_date(date.fromisoformat(d))] + [_n(per[key].get(d)) for key, _ in cols])
    return ("﻿" + buf.getvalue()).encode("utf-8")


def report_dict(report) -> dict:
    return dict(
        id=str(report.id), kind=report.kind, title=report.title, period_start=report.period_start.isoformat(),
        period_end=report.period_end.isoformat(), created_at=report.created_at.isoformat(),
        data_as_of=report.data_as_of.isoformat() if report.data_as_of else None, status=report.status,
        ai_comment=report.ai_comment, data=report.data,
    )


def render_json(report) -> bytes:
    return json.dumps(report_dict(report), ensure_ascii=False, indent=2).encode("utf-8")
