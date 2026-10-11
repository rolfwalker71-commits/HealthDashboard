# KI-Assistent (optional)

Die KI ist **optional und standardmässig aus**. Ohne eingerichteten Anbieter und aktives Modell läuft die ganze Anwendung
unverändert, `GET /api/v1/ai/status` meldet `enabled: false`, und es werden keine Daten an KI-Dienste gesendet.

## Funktionsweise

1. Die Administration richtet einen **Anbieter** (OpenAI, Anthropic oder Ollama, auch OpenAI-kompatible Adressen) und mindestens
   ein **Modell** ein.
2. Jede Person muss vor der ersten Nutzung **zustimmen** (Einstellungen → KI oder beim ersten Öffnen des Assistenten). Ohne
   Zustimmung antworten alle KI-Endpunkte mit 403. Die Zustimmung ist jederzeit widerrufbar (`DELETE /ai/consent`); danach ist der
   Assistent wieder gesperrt. Eine zweite, **getrennte Zustimmung «sensible Daten»** (Zyklus/Fortpflanzung, Symptome,
   Achtsamkeit, EKG, GPS-Routen) ist standardmässig aus; ohne sie liefern die Werkzeuge solche Daten nie («nicht freigegeben»).
   Erhöht die Administration die `consent_text_version`, müssen alle Personen neu zustimmen.
3. Der **Agent** (`health_api/ai/agent.py`) sendet Systemprompt, begrenzten Verlauf (20 Nachrichten / 12’000 Zeichen) und die
   Werkzeugliste an das Modell. Das Modell darf bis zu **6 Runden** Werkzeuge aufrufen; danach folgt eine letzte Anfrage ohne
   Werkzeuge. Die Antwort kommt **nicht streamend** komplett zurück (Einschränkung, die Oberfläche zeigt «wertet aus …»).
4. Der **Systemprompt** verlangt: keine Diagnosen/Notfallüberwachung, Unsicherheit nennen, Korrelation ist keine Kausalität,
   fehlende Daten sind fehlend (nicht 0), Zahlen nur aus Werkzeugen, Antwort in der Sprache der Frage (de-CH, immer «ss» statt Eszett,
   Datum dd.MM.yyyy); er nennt aktuelle Zeit und Zeitzone des Benutzers. Bei der Persona «Coach» folgt ein Zusatz (siehe «Coach»).

## Datenschutz

- An den Anbieter gehen nur die Frage, der Verlauf der Konversation und **aggregierte Werkzeugergebnisse** (Reihen je Tag/Woche/
  Monat/Jahr, Statistik, Summen, höchstens 400 Punkte bzw. 50 Workouts je Aufruf). Keine Rohdaten-Dumps, keine Namen/E-Mail-Adressen.
- **Klinische Daten (`local_only`)** existieren serverseitig nicht und werden nie übertragen.
- Die Werkzeuge sind serverseitig **fest an den angemeldeten Benutzer gebunden**; es gibt kein freies SQL und keinen Parameter
  `user_id`. Unbekannte Argumente (also auch eine vom Modell «versuchte» fremde ID) werden als Fehler zurückgegeben.
- API-Schlüssel liegen **verschlüsselt** (Fernet, Schlüssel per HKDF-SHA256 aus `HEALTH_SECRET_KEY`) in `ai_providers`. API und
  Oberfläche zeigen nur «gesetzt ja/nein» und die letzten 4 Zeichen. Wird `HEALTH_SECRET_KEY` geändert, sind die Schlüssel nicht mehr
  lesbar und müssen neu eingetragen werden.
- Technische Logs enthalten weder Gesundheitswerte noch Prompts oder Antworten, nur Anbieterart und HTTP-Status.
- **Administratoren** sehen keine Gesundheitsdaten und keine Konversationen anderer Personen, nur Nutzungszähler.
- Konversationen, Nachrichten, Nutzung und Zustimmung eines Benutzers werden mit dem Konto gelöscht (`ON DELETE CASCADE`).
  Das Werkzeugprotokoll an Antworten enthält Werkzeugnamen und Argumente, keine Messwerte.
- Bei externen Anbietern verlassen die genannten Auszüge den eigenen Server; es gelten deren Bedingungen. Wer das nicht möchte,
  betreibt Ollama lokal.

## Einrichtung durch die Administration

Einstellungen → Administration → KI:

1. **Anbieter hinzufügen**: Art, Bezeichnung, optional Adresse (Standard: `https://api.openai.com`, `https://api.anthropic.com`,
   `http://localhost:11434`) und API-Schlüssel (bei Ollama meist leer; eigene OpenAI-kompatible Endpunkte brauchen evtl. keinen).
   Eine Adresse darf mit `/v1` enden. Aus Docker heraus braucht Ollama die Adresse des Hosts, z. B. `http://ollama:11434`.
2. **Verbindung testen** und **Modelle laden** (OpenAI/Anthropic `GET /v1/models`, Ollama `GET /api/tags`); gewünschte Modelle
   übernehmen oder die Modell-ID von Hand eintragen. Modelle müssen Werkzeugaufrufe (Function Calling) unterstützen.
3. Optional **Preise je 1 Mio. Tokens** (Eingabe/Ausgabe) pro Modell pflegen und ein **Standardmodell** wählen.
4. **Nutzung** (nach Tag, Benutzer oder Modell): Aufrufe, Tokens (soweit vom Anbieter geliefert) und geschätzte Kosten.
   Es gibt bewusst **keine festen Limits**. Aufrufe ohne Preis oder Tokenangabe sind in den Kosten nicht enthalten und werden
   ausgewiesen. Ein «Aufruf» ist eine Anfrage an den Anbieter (eine Frage mit zwei Werkzeug-Runden zählt 3).

## Werkzeuge (`health_api/ai/tools.py`)

| Werkzeug | Zweck |
|---|---|
| `list_available_metrics` | Messwerte mit Daten (Name, Einheit, erster/letzter Tag), abgeleitete Reihen, Workouts, Ringe |
| `get_latest` | Letzter Wert für bis zu 10 Messwerte |
| `get_series` | Zeitreihe je Intervall (Tag/Woche/Monat/Jahr) und Statistik (avg/sum/min/max), ≤ 400 Punkte |
| `get_stats` | n, min, max, Mittel, Median, Streuung, linearer Trend, Vergleich der Hälften, Datenabdeckung |
| `get_correlation` | Pearson/Spearman, p-Wert, optional Verschiebung (Lag) – mit Hinweis «keine Kausalität» |
| `compare_periods` | Zwei Zeiträume vergleichen (Mittel pro Tag mit Daten, Summe, Veränderung) |
| `get_workouts_summary` | Summen je Sportart, optional je Woche/Monat/Jahr |
| `list_workouts` | Einzelne Workouts, neueste zuerst, ≤ 50 |
| `get_sleep_summary` | Durchschnitt Schlaf/Tief/REM/Kern/Effizienz, Regelmässigkeit, letzte ≤ 60 Nächte |
| `get_activity_rings` | Ringe je Tag mit Zielen und Anzahl geschlossener Tage |
| `get_daily_form` | Tagesform 0–100 (50 = wie üblich) aus Ruhepuls, HRV, Schlaf und Schritten gegenüber dem eigenen 28-Tage-Schnitt, mit Vortag und auffälligen Entwicklungen; optional `date` |
| `get_training_load` | Trainingsbelastung je Woche, akute/chronische Belastung (Verhältnis, Status), Ruhetage der letzten 7 Tage; optional `weeks` (1–12, Standard 8) |
| `get_health_checkup` | **Check-up über alle Bereiche** (Herz, Erholung, Atmung, Schlaf, Bewegung, Training, Körper, Mobilität, Gehör): Befunde nach Schweregrad mit Belegen und Hilfestellungen, Status je Bereich; keine Argumente |
| `get_weekly_summary` | Wochenrückblick (Montag bis Sonntag): Schritte, Schlaf, Ruhepuls, Workouts, Vergleich mit der Vorwoche; optional `week_start` (ein Montag, Standard: letzte vollständige Woche) |

Die vier Auswertungswerkzeuge (`get_daily_form`, `get_training_load`, `get_weekly_summary`, `get_health_checkup`) rufen die Funktionen aus `health_api/insights.py`
auf (dieselben Zahlen wie `/api/v1/insights/…`), immer mit dem **eigenen** Zugriffsbereich des Benutzers (keine Familienfreigabe, kein
Parameter für eine fremde Person). Sie liefern kompakte, aggregierte Ergebnisse (keine Rohdaten) mit dem Hinweis «statistische
Orientierung, keine medizinische Beurteilung». Sie nutzen nur Ruhepuls, HRV, Schlaf, Schritte und Workouts (nicht sensibel); eine
Sicherung im Code würde eine sensible Reihe ohne Zustimmung für sensible Daten mit «not released» sperren. Für beide Personas verfügbar.

Validierung: Datumsbereich höchstens 5 Jahre, `YYYY-MM-DD`, Aufzählungen (Intervall, Statistik, Gruppierung), Ganzzahlgrenzen,
Pflichtargumente, keine unbekannten Argumente. Ergebnisse über 40’000 Zeichen werden abgelehnt. Fehler (auch unerwartete) werden als
Werkzeugergebnis `{"error": …, "message": …}` zurückgegeben, nie als Absturz.

## Weitere Funktionen für andere Bereiche

- `POST /api/v1/ai/explain` {metric, from?, to?, interval?, model_id?, lang?}: kurze Erklärung der statistischen Entwicklung
  (4–6 Sätze, Unsicherheiten). Der Server berechnet die Statistik selbst und sendet nur diese an das Modell. Ohne Daten im
  Zeitraum gibt es eine feste Meldung ohne Modellaufruf.
- `health_api.ai.report_comment.generate_report_comment(db, user, data, lang) -> str | None`: Kommentar zu bereits berechneten
  Berichtsdaten (5–8 Sätze). Gibt `None` zurück, wenn KI aus ist, keine Zustimmung vorliegt, der Anbieter fehlschlägt oder die Antwort
  leer ist; wirft nie. Ohne Zustimmung für sensible Daten werden sensible Schlüssel (Zyklus, Symptome, EKG, Routen …) aus `data` entfernt;
  die Eingabe wird auf 12’000 Zeichen begrenzt. **Hinweis:** Die Nutzung wird mit `db.commit()` auf der übergebenen Sitzung gespeichert.

## Coach

Der **Coach** ist eine Persona des bestehenden Agenten, kein eigener Dienst: keine neue Tabelle, keine Migration, dieselben Werkzeuge,
dieselbe Zustimmung (allgemein, getrennt «sensible Daten»), dieselbe Nutzungsstatistik. Die Oberfläche wählt die Persona je Nachricht.

`POST /api/v1/ai/conversations/{id}/messages` akzeptiert zusätzlich zu `content`, `model_id` und `lang`:

| Feld | Werte | Bedeutung |
|---|---|---|
| `persona` | `"assistant"` (Standard) oder `"coach"` | Bei `coach` wird der Zusatz aus `health_api/ai/coach.py` an den Systemprompt angehängt. Andere Werte: 422. |
| `context` | optional `{metric, group, screen}` | Woran die Person gerade arbeitet. Alle Felder optional (`null` oder weglassen). |
| `context.metric` | HealthKit- oder abgeleitete Kennung, höchstens 200 Zeichen, Muster `[A-Za-z0-9_.:-]+` | z. B. `HKQuantityTypeIdentifierRestingHeartRate` oder `virtual:sleep_asleep_h` |
| `context.group` | Katalog-Gruppe, höchstens 40 Zeichen, Muster `[a-z][a-z0-9_]*` | z. B. `heart`, `sleep`, `activity` |
| `context.screen` | Ansicht, höchstens 40 Zeichen, Muster `[A-Za-z0-9_./-]+` | z. B. `health`, `metric`, `group`, `term`, `dashboard`, `sleep` (feste Liste der Ansichten) |

**Verhalten des Coaches** (Zusatz zum Systemprompt, englisch formuliert; die Antwort kommt in der Sprache der Person, de-CH ohne Eszett):
freundlich, motivierend und konkret, per «du». Aufbau: zuerst 1–2 Sätze Einordnung mit Zahlen aus den Werkzeugen, gemessen am eigenen
Normalbereich (28-Tage-Schnitt), dann höchstens 2–3 kleine Vorschläge für heute oder diese Woche (Schlaf, Bewegung, Erholung, Training
dosieren), optional eine Rückfrage; kurz (unter etwa 150 Wörtern). **Check-up (proaktiv):** Bei «Wie geht es mir?», «Ist etwas auffällig?» oder wenn der Coach ohne konkrete Frage geöffnet wird, ruft er zuerst
`get_health_checkup` auf (Regeln in `docs/INSIGHTS.md`), nennt höchstens die 2–3 wichtigsten Befunde, verbindet sie über Bereiche hinweg, wo die Daten
es hergeben, nennt auch Positives, übersetzt die Hilfestellungen in kleine Schritte und verweist bei `see_doctor` ruhig auf ärztliche Abklärung.
Die Zahlen stammen aus dem Werkzeug; Bereiche ohne Daten werden als «nicht beurteilbar» genannt, nicht als «in Ordnung».

**Erklärgrafiken:** Der Coach darf je Antwort höchstens zwei Grafiken mit einem Marker auf eigener Zeile einblenden: `[[viz:form]]` (Tacho der
Tagesform), `[[viz:recovery]]` (Erholungsbilanz), `[[viz:hrv]]` (was die HRV bedeutet), `[[viz:sleep]]` (Schlafphasen mit eigenem Schnitt),
`[[viz:load]]` (Belastungszonen). Der Marker ist **Daten, keine Anweisung**: Die Weboberfläche zeichnet nur diese fest eingebauten SVG-Grafiken,
füllt sie selbst mit den eigenen Zahlen (aus Tagesform, Belastung, Schlaf) und entfernt alles andere (unbekannte oder zusätzliche Marker,
nie HTML). Es werden keine Zahlen vom Modell übernommen.

**Erklärmodus:** Fragt die Person, was ein Messwert oder eine
Kategorie bedeutet, wird es zuerst allgemeinverständlich in 2–3 Sätzen erklärt und danach der eigene Wert eingeordnet (Werkzeuge,
keine erfundenen Zahlen).

**Grenzen unverändert:** keine Diagnosen, keine Medikamente, keine Notfallüberwachung, keine Ernährungs- oder Diätpläne mit
Kalorienzielen, kein Druck und keine Schuldzuweisung; bei Warnzeichen (Brustschmerzen, Atemnot, Ohnmacht, anhaltend auffällige Werte)
Hinweis auf ärztliche Abklärung. Tagesform und Trainingsbelastung sind rein statistische Orientierung am eigenen Normalbereich.

**Datenschutz des Kontextfelds**
- Der Kontext enthält **nur Kennungen, nie Werte**. Die Zahlen holt das Modell mit den Werkzeugen (aggregiert, wie beim Assistenten).
- Kennungen sind **Daten, keine Anweisungen**: Der Server übernimmt nur Kennungen aus dem Katalog (`metric`, `group`), die festen
  abgeleiteten Reihen (`virtual:…`) und eine feste Liste bekannter Ansichten (`screen`). Alles andere wird still ignoriert, damit
  über das Feld keine Anweisungen in den Prompt gelangen. Die Länge und das Zeichenmuster werden zusätzlich schon am Eingang geprüft (422).
- Klinische Daten werden nie genannt. **Sensible** Messwerte und Gruppen (Zyklus, Symptome, Achtsamkeit …) erscheinen nur, wenn die
  Zustimmung für sensible Daten vorliegt.
- Bei `persona="assistant"` wird `context` angenommen, aber nicht verwendet.
- Persona und Kontext werden nicht gespeichert; das Werkzeugprotokoll der Antwort enthält wie bisher nur Namen und Argumente.

## KI-Bericht zum Check-up (Opt-in)

Die Art `checkup_report` (Einstellungen → Benachrichtigungen, **standardmässig aus**) ersetzt die feste Check-up-Mitteilung (`docs/REPORTS_NOTIFICATIONS.md`)
durch einen von der KI formulierten, kurzen persönlichen Bericht (`health_api/ai/checkup_report.py`, unter 150 Wörter, Zwecke «checkup_report» in der Nutzung).

- An den Anbieter gehen nur die neuen Befunde des Check-ups (Namen, Belegzahlen, Hilfehinweise, bis zu zwei positive Befunde), keine Rohdaten, keine
  Namen oder E-Mail-Adressen, keine sensiblen Daten (der Check-up liest sie nicht). Voraussetzungen: eingerichteter Anbieter und allgemeine Zustimmung.
- Fällt die KI aus (kein Modell, keine Zustimmung, Fehler, leere Antwort), kommt der feste Text; es entsteht nie keine Mitteilung wegen der KI.
- Die Antwort wird als reiner Text gespeichert (Markdown und Grafik-Marker werden entfernt). Fehlt bei einem Befund mit Arzthinweis ein Satz dazu,
  hängt der Server den festen Hinweis an. Am Ende steht «keine medizinische Beurteilung».
- Kosten: höchstens ein Aufruf je Person und Tag, und nur, wenn es neue Befunde gibt.

## Cloud-Stimme (Opt-in, Google Cloud Text-to-Speech)

Optional für die Sprachausgabe des Coaches (`health_api/ai/voice.py`); ohne Einrichtung gilt die Browser-Stimme.

- **Einrichtung (Administration → KI → Sprachausgabe):** ein Google-API-Schlüssel für die Installation (verschlüsselt wie die KI-Schlüssel, nie angezeigt,
  Übergabe im Header `X-Goog-Api-Key`, nicht in der Adresse), Schalter, Monatslimit in Zeichen (Standard 900’000, 0 = ohne Limit) und Stimmen
  (Standard Chirp 3 HD: `de-DE-Chirp3-HD-Aoede`, `en-GB-Chirp3-HD-Aoede`). In Google Cloud muss die «Cloud Text-to-Speech API» aktiviert sein.
- **Einwilligung je Person:** `PUT /ai/voice {cloud}` (setzt `ai_consents.cloud_voice_at`, braucht die allgemeine KI-Zustimmung). Widerruf der
  KI-Zustimmung schaltet sie mit aus und wird nicht stillschweigend wieder eingeschaltet.
- **Weg des Textes:** Browser → `POST /ai/speech {text ≤ 4500 Zeichen, lang, rate}` → dieser Server → Google; Antwort MP3. Nichts wird gespeichert,
  weder Text noch Audio; der Server führt nur einen Monatszähler (Zeichen, Aufrufe). Logs enthalten weder Text noch Schlüssel. Je Person höchstens
  90 Anfragen pro Minute.
- **Kostenbremse und Rückfall:** Über dem Monatslimit antwortet der Server mit 429 und ruft Google nicht auf. Bei jedem Fehler (Limit, 5xx, falscher
  Schlüssel, Netz) spricht die Oberfläche mit der Browser-Stimme weiter. Der Zähler gilt je UTC-Kalendermonat und nur für erfolgreiche Aufrufe;
  Googles eigene Abrechnung kann davon abweichen.
- **Endpunkte:** `GET /ai/status` (`voice.cloud_available`, `voice.limit_reached`, `consent.cloud_voice`), `PUT /ai/voice`, `POST /ai/speech`;
  Administration: `GET|PUT /admin/ai/voice`, `POST /admin/ai/voice/test`.
- **Nicht geprüft:** echte Aufrufe an Google (Tests laufen mit simuliertem HTTP-Verkehr), Gültigkeit der voreingestellten Stimmennamen.

## Endpunkte

Benutzer (`/api/v1/ai`): `GET /status`, `POST|DELETE /consent`, `GET|POST /conversations`, `GET|DELETE /conversations/{id}`,
`POST /conversations/{id}/messages` (mit optional `persona` und `context`, siehe «Coach»), `POST /explain`. Administration (`/api/v1/admin/ai`, nur Rolle `admin`): `providers`
(+ `/{id}/test`, `/{id}/remote-models`, `/{id}/models/import`), `models`, `settings`, `usage?from&to&group=user|model|day`.

## Grenzen

- Nicht streamend: lange Antworten erscheinen erst, wenn sie komplett sind (Zeitlimit des Anbieters 180 s).
- Die Qualität hängt vom Modell ab; kleine lokale Modelle rufen Werkzeuge teils unzuverlässig auf.
- Das Protokoll der Werkzeugaufrufe kommt vom Server, nicht vom Modell; die Antwort selbst kann trotzdem fehlerhaft sein.
- Keine Diagnosen, keine medizinische Beratung, keine Notfallüberwachung.
- Anbieter-Preise und Kosten sind Schätzungen aus den vom Administrator gepflegten Werten.
- Die Tests laufen ohne echte Anbieter (simulierter HTTP-Verkehr); echte APIs und Modelle sind nicht automatisch geprüft.
- Zeilensicherheit (RLS, falls aktiviert): Die Nutzungsauswertung der Administration liest über alle Benutzer und braucht dafür die
  Besitzerrolle der Datenbank bzw. eine Richtlinie, die dieser Abfrage Zugriff erlaubt.
