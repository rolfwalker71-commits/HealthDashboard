"""Textkatalog für Benachrichtigungen und Push (de-CH / en). Neutral und rein statistisch formuliert, nie «ß».
Push-Texte enthalten keine Gesundheitswerte."""

NOTE_DE = "Das ist eine rein statistische Beobachtung und keine medizinische Beurteilung."
NOTE_EN = "This is a purely statistical observation and not a medical assessment."

T: dict[str, dict[str, str]] = {
    "de": {
        "app": "Health Analytics",
        "sync_problem.title": "Synchronisation prüfen",
        "sync_problem.body": "Seit mehr als 48 Stunden wurden keine neuen Daten synchronisiert. Öffne die Health Sync App auf deinem iPhone, damit die Daten wieder aktuell sind.",
        "import_error.title": "Hinweis zum Datenimport",
        "import_error.body": "Beim Import sind {count} technische Meldungen aufgetreten. Details findest du unter Einstellungen > Synchronisation.",
        "report_ready.title": "Bericht fertig",
        "goal_progress.title": "Zwischenstand zu deinem Ziel",
        "goal_progress.body": "Du hast {pct} % deines Ziels «{goal}» ({period}) erreicht.",
        "goal_achieved.title": "Ziel erreicht",
        "goal_achieved.body": "Du hast dein Ziel «{goal}» ({period}) erreicht.",
        "trend.title": "Auffällige Entwicklung",
        "trend.up": "Dein 7-Tage-Mittel bei «{metric}» liegt ungewöhnlich hoch im Vergleich zu deinen letzten Wochen. " + NOTE_DE,
        "trend.down": "Dein 7-Tage-Mittel bei «{metric}» liegt ungewöhnlich tief im Vergleich zu deinen letzten Wochen. " + NOTE_DE,
        "admin_message.title": "Mitteilung der Administration",
        "push.sync_problem": "Es gibt einen Hinweis zur Synchronisation.",
        "push.import_error": "Es gibt einen Hinweis zum Datenimport.",
        "push.report_ready.weekly": "Dein Wochenbericht ist fertig.",
        "push.report_ready.monthly": "Dein Monatsbericht ist fertig.",
        "push.report_ready.custom": "Dein Bericht ist fertig.",
        "push.goal_progress": "Es gibt einen neuen Zwischenstand zu deinen Zielen.",
        "push.goal_achieved": "Ein Ziel wurde erreicht.",
        "push.trend": "Es gibt eine neue Auswertung zu deinen Daten.",
        "push.admin_message": "Du hast eine neue Mitteilung.",
        "push.test.title": "Testbenachrichtigung", "push.test.body": "Web-Push funktioniert auf diesem Gerät.",
        "period.day": "Tag", "period.week": "Woche", "period.month": "Monat",
        "m.resting_hr": "Ruhepuls", "m.hrv": "HRV", "m.weight": "Gewicht", "m.sleep": "Schlafdauer",
    },
    "en": {
        "app": "Health Analytics",
        "sync_problem.title": "Check synchronisation",
        "sync_problem.body": "No new data has been synchronised for more than 48 hours. Open the Health Sync app on your iPhone to bring your data up to date.",
        "import_error.title": "Note on data import",
        "import_error.body": "{count} technical messages occurred during import. Details are under Settings > Synchronisation.",
        "report_ready.title": "Report ready",
        "goal_progress.title": "Progress on your goal",
        "goal_progress.body": "You have reached {pct}% of your goal \"{goal}\" ({period}).",
        "goal_achieved.title": "Goal reached",
        "goal_achieved.body": "You reached your goal \"{goal}\" ({period}).",
        "trend.title": "Notable development",
        "trend.up": "Your 7-day average for \"{metric}\" is unusually high compared with your recent weeks. " + NOTE_EN,
        "trend.down": "Your 7-day average for \"{metric}\" is unusually low compared with your recent weeks. " + NOTE_EN,
        "admin_message.title": "Message from the administration",
        "push.sync_problem": "There is a note about synchronisation.",
        "push.import_error": "There is a note about data import.",
        "push.report_ready.weekly": "Your weekly report is ready.",
        "push.report_ready.monthly": "Your monthly report is ready.",
        "push.report_ready.custom": "Your report is ready.",
        "push.goal_progress": "There is a new progress update on your goals.",
        "push.goal_achieved": "A goal was reached.",
        "push.trend": "There is a new summary of your data.",
        "push.admin_message": "You have a new message.",
        "push.test.title": "Test notification", "push.test.body": "Web push works on this device.",
        "period.day": "day", "period.week": "week", "period.month": "month",
        "m.resting_hr": "resting heart rate", "m.hrv": "HRV", "m.weight": "weight", "m.sleep": "sleep duration",
    },
}


def nt(lang: str, key: str, **kw: object) -> str:
    text = T.get(lang, T["de"]).get(key) or T["de"][key]
    return text.format(**kw) if kw else text
