"""Textkatalog für serverseitig erzeugte Texte (Berichte). Sprache: de (de-CH) oder en. Nie «ß»."""

TEXTS: dict[str, dict[str, str]] = {
    "de": {
        "title.weekly": "Wochenbericht", "title.monthly": "Monatsbericht", "title.custom": "Bericht",
        "app": "Health Analytics",
        "disclaimer": "Dieser Bericht ist eine rein statistische Auswertung deiner Daten und keine medizinische Beurteilung.",
        "footer.period": "Zeitraum", "footer.user": "Benutzer", "footer.asof": "Datenstand", "footer.page": "Seite {n} von {total}",
        "asof.none": "unbekannt",
        "section.summary": "Kennzahlen", "section.trends": "Trends im Vergleich zur Vorperiode",
        "section.workouts": "Workouts nach Sportart", "section.rings": "Aktivitätsringe",
        "section.missing": "Hinweise auf fehlende Daten", "section.charts": "Diagramme", "section.ai": "KI-Kommentar",
        "col.metric": "Kennzahl", "col.value": "Wert", "col.previous": "Vorperiode", "col.change": "Veränderung",
        "col.days": "Tage mit Daten", "col.missing": "Tage ohne Messung", "col.sport": "Sportart", "col.count": "Anzahl",
        "col.distance": "Distanz", "col.duration": "Dauer", "col.energy": "Energie", "col.date": "Datum", "col.unit": "Einheit",
        "m.steps": "Schritte", "m.active_energy": "Aktive Energie", "m.resting_hr": "Ruhepuls", "m.hrv": "HRV (SDNN)",
        "m.weight": "Gewicht", "m.sleep": "Schlaf", "m.workouts": "Workouts", "m.rings": "Aktivitätsringe",
        "u.steps": "Schritte", "u.kcal": "kcal", "u.bpm": "1/min", "u.ms": "ms", "u.kg": "kg", "u.h": "h", "u.km": "km", "u.min": "min",
        "sum.steps_total": "Schritte gesamt", "sum.steps_avg": "Schritte pro Tag (Ø)", "sum.energy_total": "Aktive Energie gesamt",
        "sum.energy_avg": "Aktive Energie pro Tag (Ø)", "sum.rhr": "Ruhepuls (Ø)", "sum.hrv": "HRV (Ø)",
        "sum.weight_last": "Gewicht (letzter Wert)", "sum.weight_change": "Gewichtsänderung im Zeitraum",
        "sum.sleep_avg": "Schlafdauer pro Nacht (Ø)", "sum.sleep_eff": "Schlafeffizienz (Ø)", "sum.sleep_reg": "Schlafregelmässigkeit (0–100)",
        "sum.workouts": "Workouts gesamt", "sum.rings_all": "Tage mit allen drei Ringen erreicht",
        "sum.rings_move": "Tage Bewegungsziel erreicht", "sum.rings_exercise": "Tage Trainingsziel erreicht",
        "sum.rings_stand": "Tage Stehziel erreicht",
        "dir.up": "höher", "dir.down": "tiefer", "dir.flat": "unverändert", "trend.none": "Kein Vergleich möglich (zu wenig Daten in der Vorperiode).",
        "missing.none": "Für alle Kennzahlen liegen im Zeitraum Daten vor.",
        "missing.line": "{metric}: an {missing} von {total} Tagen ohne Messung. Diese Tage fliessen nicht als 0 in die Auswertung ein.",
        "missing.nodata": "{metric}: im ganzen Zeitraum keine Daten.",
        "workouts.none": "Keine Workouts im Zeitraum.", "rings.none": "Keine Aktivitätsdaten im Zeitraum.",
        "chart.steps": "Schritte pro Tag", "chart.resting_hr": "Ruhepuls", "chart.weight": "Gewicht", "chart.sleep": "Schlafdauer pro Nacht (h)",
        "chart.nodata": "Keine Daten für dieses Diagramm.",
        "generated": "Erstellt am {when}", "footer.sources": "Datenquellen", "ai.note": "Automatisch erzeugter Kommentar, keine medizinische Beurteilung.",
        "n.of": "{a} von {b}",
        "csv.report": "Bericht", "csv.user": "Benutzer", "csv.period": "Zeitraum", "csv.asof": "Datenstand",
        "csv.daily": "Tageswerte",
        "n.report_ready.title": "Bericht fertig", "n.report_ready.weekly": "Dein Wochenbericht ist fertig.",
        "n.report_ready.monthly": "Dein Monatsbericht ist fertig.", "n.report_ready.custom": "Dein Bericht ist fertig.",
    },
    "en": {
        "title.weekly": "Weekly report", "title.monthly": "Monthly report", "title.custom": "Report",
        "app": "Health Analytics",
        "disclaimer": "This report is a purely statistical summary of your data and not a medical assessment.",
        "footer.period": "Period", "footer.user": "User", "footer.asof": "Data as of", "footer.page": "Page {n} of {total}",
        "asof.none": "unknown",
        "section.summary": "Key figures", "section.trends": "Trends compared with the previous period",
        "section.workouts": "Workouts by sport", "section.rings": "Activity rings",
        "section.missing": "Notes on missing data", "section.charts": "Charts", "section.ai": "AI comment",
        "col.metric": "Metric", "col.value": "Value", "col.previous": "Previous period", "col.change": "Change",
        "col.days": "Days with data", "col.missing": "Days without measurement", "col.sport": "Sport", "col.count": "Count",
        "col.distance": "Distance", "col.duration": "Duration", "col.energy": "Energy", "col.date": "Date", "col.unit": "Unit",
        "m.steps": "Steps", "m.active_energy": "Active energy", "m.resting_hr": "Resting heart rate", "m.hrv": "HRV (SDNN)",
        "m.weight": "Weight", "m.sleep": "Sleep", "m.workouts": "Workouts", "m.rings": "Activity rings",
        "u.steps": "steps", "u.kcal": "kcal", "u.bpm": "bpm", "u.ms": "ms", "u.kg": "kg", "u.h": "h", "u.km": "km", "u.min": "min",
        "sum.steps_total": "Total steps", "sum.steps_avg": "Steps per day (avg)", "sum.energy_total": "Total active energy",
        "sum.energy_avg": "Active energy per day (avg)", "sum.rhr": "Resting heart rate (avg)", "sum.hrv": "HRV (avg)",
        "sum.weight_last": "Weight (last value)", "sum.weight_change": "Weight change in period",
        "sum.sleep_avg": "Sleep per night (avg)", "sum.sleep_eff": "Sleep efficiency (avg)", "sum.sleep_reg": "Sleep regularity (0–100)",
        "sum.workouts": "Total workouts", "sum.rings_all": "Days all three rings closed",
        "sum.rings_move": "Days move goal reached", "sum.rings_exercise": "Days exercise goal reached",
        "sum.rings_stand": "Days stand goal reached",
        "dir.up": "higher", "dir.down": "lower", "dir.flat": "unchanged", "trend.none": "No comparison possible (too little data in the previous period).",
        "missing.none": "There is data for all metrics in this period.",
        "missing.line": "{metric}: no measurement on {missing} of {total} days. These days are not counted as 0.",
        "missing.nodata": "{metric}: no data in the whole period.",
        "workouts.none": "No workouts in this period.", "rings.none": "No activity data in this period.",
        "chart.steps": "Steps per day", "chart.resting_hr": "Resting heart rate", "chart.weight": "Weight", "chart.sleep": "Sleep per night (h)",
        "chart.nodata": "No data for this chart.",
        "generated": "Created on {when}", "footer.sources": "Data sources", "ai.note": "Automatically generated comment, not a medical assessment.",
        "n.of": "{a} of {b}",
        "csv.report": "Report", "csv.user": "User", "csv.period": "Period", "csv.asof": "Data as of",
        "csv.daily": "Daily values",
        "n.report_ready.title": "Report ready", "n.report_ready.weekly": "Your weekly report is ready.",
        "n.report_ready.monthly": "Your monthly report is ready.", "n.report_ready.custom": "Your report is ready.",
    },
}


def tr(lang: str, key: str, **kw: object) -> str:
    text = TEXTS.get(lang, TEXTS["de"]).get(key) or TEXTS["de"][key]
    return text.format(**kw) if kw else text


SPORTS: dict[str, dict[str, str]] = {
    "de": {"running": "Laufen", "walking": "Gehen", "cycling": "Radfahren", "hiking": "Wandern", "swimming": "Schwimmen",
           "yoga": "Yoga", "traditional_strength_training": "Krafttraining", "functional_strength_training": "Funktionelles Krafttraining",
           "high_intensity_interval_training": "HIIT", "rowing": "Rudern", "elliptical": "Crosstrainer", "other": "Andere"},
    "en": {"running": "Running", "walking": "Walking", "cycling": "Cycling", "hiking": "Hiking", "swimming": "Swimming",
           "yoga": "Yoga", "traditional_strength_training": "Strength training", "functional_strength_training": "Functional strength training",
           "high_intensity_interval_training": "HIIT", "rowing": "Rowing", "elliptical": "Elliptical", "other": "Other"},
}


def sport_label(lang: str, name: str) -> str:
    return SPORTS.get(lang, SPORTS["de"]).get(name) or name.replace("_", " ").capitalize()
