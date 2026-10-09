# Berichte, Benachrichtigungen, Ziele und Web-Push

Stand: Phase 5, Teil B. Gilt für Backend (`services/api/health_api/reporting`, `notify`, Router `reports`, `notifications`, `goals`, `push`) und Web-PWA.

## Grundsätze

- Keine E-Mail-Zustellung. Berichte und Hinweise erscheinen in der Web-PWA, optional zusätzlich als Web-Push.
- Keine Diagnosen, keine Notfallalarme. Hinweise zu Entwicklungen sind rein statistisch formuliert («ungewöhnlich im Vergleich zu deinen letzten Wochen») und enthalten den Hinweis, dass sie keine medizinische Beurteilung sind.
- Fehlende Messungen werden als fehlend ausgewiesen, nie als 0 gerechnet.
- Berichte enthalten keine GPS-Koordinaten und keinen Benutzernamen im gespeicherten Inhalt (der Name erscheint nur im PDF/CSV-Kopf).
- Jeder Benutzer sieht nur eigene Berichte, Ziele und Benachrichtigungen. Fremde IDs liefern 404.
- Technische Logs enthalten keine Gesundheitswerte (nur Fehlerklassen).
- Formate: Datum `dd.MM.yyyy`, Zeit `HH:mm` (24 h, Zeitzone des Benutzers), Zahlen im Schweizer Format (Tausendertrenner ’, Dezimalpunkt). Intern ISO 8601 UTC. Serverseitige Texte (PDF, CSV, Benachrichtigungen) in der Sprache des Benutzers (`de-CH` oder `en`), Textkataloge in `reporting/texts.py` und `notify/texts.py`.

## Berichte

Tabellen `reports` und `report_schedules` (Migration `0006`, Zweig ab `0004`).

| Art | Zeitraum |
|---|---|
| `weekly` | letzte vollständige Kalenderwoche (Montag bis Sonntag) in der Zeitzone des Benutzers |
| `monthly` | letzter vollständiger Kalendermonat |
| `custom` | frei gewählt, höchstens 400 Tage, Ende nicht in der Zukunft |

Inhalt: Kennzahlen (Schritte Σ/Ø pro Tag, aktive Energie, Ruhepuls, HRV, Gewicht inkl. Änderung, Schlaf Ø/Effizienz/Regelmässigkeit, Workouts nach Sportart, Aktivitätsringe), Trends gegenüber der Vorperiode in % mit Richtung (unter 2 % «unverändert»), Hinweise auf fehlende Daten (Tage ohne Messung je Kennzahl), Tageswerte für Diagramme, Datenstand (letzte Synchronisation), optional KI-Kommentar.

Der KI-Kommentar wird nur bei `include_ai` über `health_api.ai.report_comment.generate_report_comment(db, user, data, lang)` geholt. Fehlt das Modul oder liefert es nichts bzw. einen Fehler, wird der Bericht ohne Kommentar erstellt.

Endpunkte: `POST /reports`, `GET /reports`, `GET /reports/{id}`, `DELETE /reports/{id}`, `GET /reports/{id}/pdf|csv|json`, `GET/PUT /reports/schedules`.

- **PDF**: A4, reportlab, Standardschrift Helvetica (WinAnsi; nicht darstellbare Zeichen werden durch «?» ersetzt). Kopf mit Titel, Fuss mit Zeitraum, Benutzer, Datenstand, Seitenzahl «Seite n von N» und Hinweis «keine medizinische Beurteilung». Diagramme mit `reportlab.graphics` (Balken/Linien, Lücken bleiben Lücken).
- **CSV**: Semikolon, UTF-8 mit BOM, Datum `dd.MM.yyyy`, Zahlen ohne Tausendertrenner. Tage ohne Messung bleiben leere Zellen.
- **JSON**: der gespeicherte Bericht samt Kennzahlen.

### Zeitpläne

Standard: beide Pläne ausgeschaltet (Opt-in unter «Berichte > Automatische Berichte»). Der Worker prüft stündlich (Minute 7). Ein Bericht wird fällig am Montag bzw. am 1. des Monats ab 04:00 Ortszeit des Benutzers und noch während 2 Tagen (Nachholen nach einem Ausfall). Je Benutzer, Art und Periode entsteht höchstens ein automatischer Bericht (eindeutiger `auto_key`, auch bei parallelen Workern). Danach folgt die Benachrichtigung «Bericht fertig».

## Benachrichtigungen

Tabellen `notifications`, `notification_settings`, `notification_events`, `push_subscriptions`.

| Art | Auslöser | Begrenzung |
|---|---|---|
| `sync_problem` | letzte erfolgreiche Synchronisation eines nicht widerrufenen Geräts mehr als 48 h her | 1× pro Tag |
| `import_error` | gemeldete Importfehler (`sync_errors`) der letzten 24 h | 1× pro Tag |
| `report_ready` | automatischer Bericht fertig | je Bericht |
| `goal_progress` | 50 % und 80 % eines «mindestens»-Ziels | je Ziel und Periode je Stufe 1× |
| `goal_achieved` | Ziel erreicht | je Ziel und Periode 1× |
| `trend` | 7-Tage-Mittel von Ruhepuls, HRV, Gewicht oder Schlafdauer weicht um mehr als 2 Standardabweichungen (der Tageswerte) vom Mittel der 90 Tage davor ab | 1× pro Woche und Kennzahl |
| `admin_message` | `POST /admin/notifications` (alle oder einzelne Benutzer) | – |

Trend-Voraussetzungen: mindestens 4 Tage in der Woche, mindestens 20 Tage Basis, Standardabweichung grösser 0 und Abweichung mindestens 2 % des Basismittels. Texte nennen keine Werte.

Einstellungen (`GET/PUT /notifications/settings`): je Art «in der App» und «Push». Standard: alle Arten an. Ausgeschaltete Arten werden nicht erzeugt und nicht gepusht. Die Merker in `notification_events` verhindern Wiederholungen auch dann, wenn eine Meldung gelöscht oder eine Art zwischenzeitlich ausgeschaltet wurde.

Administratoren können Mitteilungen senden, lesen dabei aber keine Gesundheitsdaten. Das Audit-Protokoll enthält nur die Zahl der Empfänger, nicht den Text.

Aufräumen (täglich 03:30): gelesene Meldungen nach 90 Tagen, alle nach 365 Tagen, Merker nach 400 Tagen.

## Ziele

Tabelle `goals`: Kennzahl (HealthKit-Typ oder `virtual:*`, nur Summen-, Mittelwert- und «letzter Wert»-Typen), Periode `day|week|month`, Zielwert, Vergleich `gte|lte`, aktiv.

- Wert der Periode: Summe bei kumulativen Kennzahlen, Mittel der Tageswerte bei Mittelwert-Kennzahlen, letzter Wert bei «latest» (z. B. Gewicht).
- `GET /goals/progress`: aktueller Stand, Fortschritt in %, erreicht ja/nein, Reihe der letzten Perioden (14 Tage, 8 Wochen, 6 Monate).
- «Höchstens»-Ziele sind erst am Periodenende entschieden; die Erreichung wird beim Abschluss der Periode gemeldet. Ein neues Ziel meldet nie rückwirkend eine Periode vor seiner Erstellung.
- Auswertung im Worker alle 15 Minuten.
- Dashboard: Widget-Art `goal` mit `goal_id`.

## Web Push (VAPID)

- Das Schlüsselpaar entsteht beim ersten Bedarf (`GET /push/vapid-public-key`) und liegt in `system_settings` (`vapid`). Der private Schlüssel ist mit Fernet verschlüsselt; der Schlüssel wird per HKDF-SHA256 aus `HEALTH_SECRET_KEY` abgeleitet. **Wird `HEALTH_SECRET_KEY` geändert, ist der gespeicherte private Schlüssel nicht mehr lesbar**; den Eintrag `vapid` in `system_settings` löschen, dann wird ein neues Paar erzeugt (alle Geräte müssen Push neu aktivieren).
- Absender (VAPID-`sub`): Umgebungsvariable `HEALTH_VAPID_SUBJECT`, Standard `mailto:admin@example.com`. Für den Betrieb eine echte Adresse eintragen (`mailto:…` oder `https://…`); Apple lehnt ungültige Absender ab.
- Endpunkte: `GET /push/vapid-public-key`, `POST /push/subscribe`, `DELETE /push/subscribe`, `POST /push/test`. Ein Endpunkt gehört immer nur einem Benutzer (erneutes Anmelden auf demselben Gerät übernimmt das Abo).
- Versand über `health_api.notify.push.sender` (austauschbar, in Tests ersetzt). Abos, die der Push-Dienst mit 404 oder 410 abweist, werden gelöscht; andere Fehler lassen das Abo bestehen. Push-Fehler verhindern nie die Benachrichtigung selbst.
- Push-Texte sind neutral («Dein Wochenbericht ist fertig.») und enthalten keine Gesundheitswerte.

### Voraussetzungen im Browser

- Serviceworker `src/sw.ts` (`injectManifest`): Precache der App-Shell, Navigations-Ersatzseite ohne `/api`, **kein** Caching von API-Antworten; `push` zeigt die Meldung, `notificationclick` öffnet die interne Zielseite (nur Pfade der App).
- Die Erlaubnis wird erst nach Klick auf «Push aktivieren» angefragt (Einstellungen > Benachrichtigungen).
- **iPhone/iPad**: Web Push gibt es nur für Web-Apps auf dem Home-Bildschirm (iOS/iPadOS 16.4 oder neuer): in Safari «Teilen > Zum Home-Bildschirm», die App von dort starten, dann «Push aktivieren» und die Erlaubnis bestätigen. Im normalen Safari-Tab zeigt die App stattdessen diese Anleitung. Zudem braucht der Server eine vom Gerät erreichbare HTTPS-Adresse.
- Blockierte Benachrichtigungen lassen sich nur in den Browser- bzw. Geräteeinstellungen wieder freigeben.

## Datenschutz

- Gespeichert werden Berichtskennzahlen (aggregierte Werte, keine Rohdaten, keine Koordinaten), Benachrichtigungstexte ohne Messwerte, Push-Adresse samt Schlüsseln und Browserkennung (nur auf dem eigenen Server).
- Beim Löschen eines Kontos werden Berichte, Zeitpläne, Benachrichtigungen, Einstellungen, Merker, Push-Abos und Ziele per Fremdschlüssel (`ON DELETE CASCADE`) entfernt.
- Der KI-Kommentar unterliegt den Zustimmungen und Einstellungen des KI-Moduls.

## Grenzen

- Berichte entstehen synchron; bei sehr langen Zeiträumen (bis 400 Tage) kann das einige Sekunden dauern.
- Das PDF nutzt Helvetica: Zeichen ausserhalb WinAnsi (z. B. Emojis, CJK) erscheinen als «?».
- Trendhinweise brauchen genügend Daten (siehe oben); bei lückenhaften Daten entsteht keine Meldung.
- Die Zielauswertung läuft alle 15 Minuten, nicht sofort nach einer Synchronisation.
- Push-Zustellung hängt vom Push-Dienst des Browsers/Betriebssystems ab und ist nicht garantiert. Der echte Versand wurde nicht gegen einen realen Push-Dienst getestet.
- Zeitpläne laufen nur, solange der Worker aktiv ist; nach einem Ausfall wird höchstens 2 Tage nachgeholt.
