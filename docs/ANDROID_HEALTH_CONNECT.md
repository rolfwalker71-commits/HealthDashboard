# Erweiterung für Android (Health Connect): Analyse und Plan

Stand: 02.12.2026.

**Umgesetzt am 02.12.2026** (Kapitel 3 war der Plan davor): Herkunft in Datenbank, API, Web und Berichten; Record-ID mit Ersetzen und Löschen; Zusammenführen doppelter Trainings; RMSSD als eigener Typ; Android-App in `apps/android/` (siehe dortiges README). Apple wird mit neutralem Symbol und Namen gezeigt, Health Connect mit dem offiziellen Logo.
**Offen:** RMSSD fliesst noch nicht in Tagesform, Check-up, Insights und Berichte ein; Hauttemperatur ist nicht umgesetzt; kein Test auf einem echten Gerät mit Uhr.

Grundlage: Code auf `main` und die Android-Entwicklerseiten (Quellen am Ende).

## 1. Ausgangslage

Die Web-App zeigt nur an, was auf dem Server liegt. Dorthin liefert bisher einzig die iOS-App «Health Sync» (HealthKit).

| Bereich | Heute auf Apple zugeschnitten |
|---|---|
| Datentypen | HealthKit-Kennungen (`HKQuantityTypeIdentifier…`) sind die internen Typnamen in DB, API, Web, KI, Berichten |
| IDs | `hk_uuid` (UUID) für Deduplizierung und Löschen |
| Gerät | `platform` erlaubt nur `ios`, `web`, `other` (`schemas.py`) |
| Quellen | `source_name`, `source_bundle`, `source_device`; keine Angabe der Plattform |
| Aggregation | Bei Summen bevorzugt `aggregate.py` Quellen mit «watch» im Namen |
| Workouts | `activity_type` ist die HealthKit-Zahl |
| Texte | z. B. «Installiere die Health-Sync-App auf dem iPhone», KI-Prompt nennt «Apple Health data» |

## 2. Grundentscheid

**Empfehlung:** Die HK-Kennungen bleiben als interne, kanonische Typnamen. Die Android-App übersetzt Health Connect in diese Namen und Einheiten. Eine Umbenennung würde Daten, API, Web, KI und Tests gleichzeitig treffen und bringt Nutzern nichts.

Neu dazu kommt überall die **Herkunft** (`origin`): `apple_health` oder `health_connect`.

## 3. Was ist wo zu tun

### 3.1 Katalog (`packages/health-catalog/`)
- In `generate.py` je Typ die Health-Connect-Entsprechung ergänzen (Record-Klasse, Feld, Umrechnung) oder «nicht verfügbar».
- Viertes Ziel für die Android-Ressourcen; `matrix.py` um eine Android-Spalte erweitern.
- `test_catalog_copies_are_current` auf alle Kopien ausdehnen.

### 3.2 Datenbank (neue Migration `0012`)
- `origin` in `health_samples`, `workouts`, `activity_summaries`, `ecg_records`; Bestand = `apple_health`.
- `daily_aggregates`: Liste der Herkünfte, die in den Wert eingeflossen sind.
- `source_record_id` (Text) für die Health-Connect-Record-ID, mit Index je Benutzer.
- Falls eine neue Tabelle entsteht: Regeln aus `CLAUDE.md` (RLS, Export, Löschung).

### 3.3 API
- `platform` um `android` erweitern. `origin` setzt der Server aus der Geräteplattform, nicht der Client.
- **Aktualisierungen:** Health-Connect-Records können geändert werden. Heute werden bekannte UUIDs übersprungen (`routers/sync.py`), Änderungen gingen verloren. Es braucht ein Upsert.
- **Löschungen:** Health Connect meldet nur die Record-ID. Ein Record (z. B. Herzfrequenzserie, Blutdruck) wird zu mehreren Samples, also Löschen über `source_record_id`.
- `hk_uuid` für Android deterministisch ableiten (UUIDv5 aus Record-ID und Index).
- Leseendpunkte liefern `origins`: `/data/types`, `/series`, `/sparklines`, `/latest`, `/samples`, Workouts, Schlaf, Analysen, Insights, Sync-Status.

### 3.4 Zusammenführen, wenn jemand beides hat
| Daten | Stand heute | Nötig |
|---|---|---|
| Summen (Schritte, Energie) | eine primäre Quelle je Tag, keine Doppelzählung | «Watch» auch über den Gerätetyp erkennen, nicht nur über den Namen |
| Schlaf | eine primäre Quelle je Sitzung | prüfen, sonst nichts |
| Mittelwerte (Puls usw.) | alle Quellen gemischt | akzeptieren oder Vorrang einstellbar machen |
| Workouts | **keine Deduplizierung** | Doppelte erkennen (Zeitüberlappung und Sportart) |
| Aktivitätsringe | ein Eintrag je Tag, nur Apple | bleibt Apple |

Health Connect enthält oft selbst mehrere Apps (Samsung Health, Fitbit, Garmin …). Dieselbe Regel gilt dort.

### 3.5 Werte, die nicht gleich sind
- **HRV:** Apple liefert SDNN, Health Connect RMSSD. **Nie zusammenlegen.** Neuer Typ; Check-up, Insights, Berichte, Watch-Hinweise und Dashboard-Vorlage verwenden heute SDNN und müssen RMSSD getrennt kennen.
- **Temperatur im Schlaf:** `SkinTemperatureRecord` ist anders aufgebaut als die Handgelenktemperatur von Apple (nach meinem Kenntnisstand Abweichungen zu einem Basiswert; prüfen).
- **Sauerstoffsättigung, Körperfett:** intern Anteil 0..1; Health Connect rechnet in Prozent.
- **Schlafphasen:** LIGHT → Kernschlaf (3), DEEP → 4, REM → 5, SLEEPING → 1, AWAKE → 2, Sitzung → im Bett (0).
- **Workout-Sportarten:** Tabelle von Health-Connect-`ExerciseType` auf die internen Nummern und Namen.
- **Ruheenergie:** Health Connect kennt Grundumsatz (Leistung) und Gesamtenergie, nicht denselben Wert wie HealthKit.
- **Distanz:** ein Typ ohne Sportart; HealthKit trennt Gehen, Rad, Schwimmen.

### 3.6 Was es auf Android nicht gibt
EKG, Aktivitätsringe mit Zielen, Stehstunden sowie (nicht in der Typenliste) Symptome, Hörbelastung und die Geh-Kennzahlen von Apple. Die Oberfläche muss das als «auf Android nicht verfügbar» zeigen statt als fehlende Daten.

### 3.7 Neue Android-App (`apps/android/`)
Kotlin, Jetpack Compose, `connect-client`. Gleicher Umfang wie die iOS-App, keine Analysen.

| iOS heute | Android |
|---|---|
| `APIClient`, Keychain | HTTP-Client, Keystore |
| `SyncEngine`, `SyncStore` | gleiche Logik, Room |
| `HealthKitService`, Adapter | Health-Connect-Reader und Mapping |
| Anker (HKQueryAnchor) | Changes-Token je Datentyp |
| `BackgroundScheduler` | WorkManager |
| Widget | Glance-Widget (optional) |
| Onboarding, Berechtigungen, Geräte, Einstellungen | Compose-Bildschirme, de-CH und en |

Fallstricke:
- Ungenutzte Changes-Tokens verfallen nach 30 Tagen; dann neu lesen und deduplizieren. Löschungen aus der Lücke fehlen dabei.
- Ältere Daten als 30 Tage brauchen `READ_HEALTH_DATA_HISTORY`.
- Hintergrund-Sync braucht `READ_HEALTH_DATA_IN_BACKGROUND` und eine Verfügbarkeitsprüfung.
- GPS-Routen haben eine eigene Berechtigung (`READ_EXERCISE_ROUTE`).
- Health Connect braucht Android 9 oder neuer; ab Android 14 eingebaut, davor separat zu installieren.

### 3.8 Web: Herkunft sichtbar machen
- Eine Komponente `OriginBadge` mit `origins: ("apple_health" | "health_connect")[]`. Ein Eintrag = ein Logo, zwei = beide nebeneinander, mit Text für Screenreader und Tooltip.
- Einsetzen in: `MetricTile`, `MetricDetail`, Heute-Kacheln, Widgets, Gesundheitsliste, Workouts (Liste und Detail), Schlaf, Analysen, Sync-Status und Geräteliste.
- Bei Zeiträumen gilt die Vereinigung aller Herkünfte im angezeigten Zeitraum. Berechnete Werte (Tagesform, Check-up) zeigen die Herkunft ihrer Eingaben.
- Zusätzlich den Namen der Quell-App nennen (Google empfiehlt Symbol und Name der Quelle).
- Auch in PDF-/CSV-Berichten, Datenexport und Familienansicht.
- Texte in `i18n` (de und en) plattformneutral formulieren.

### 3.9 Logos und Markenregeln
- **Health Connect:** offizielles Logo von der Seite «UI guidelines» herunterladen, nur auf weissem oder sehr hellem Grund (schwarz nur wenn nötig). Im Dunkelmodus also auf hellem Plättchen.
- **Apple:** nicht das Apfel-Logo verwenden. In Frage kommt das Apple-Health-Symbol aus Apples offiziellen Vorlagen, unverändert und nie als Ersatz für den Namen. Die Regeln sind auf iOS-Apps ausgerichtet; ob die Anzeige in einer Web-App gedeckt ist, ist **nicht geklärt**. Sichere Alternative: eigenes neutrales Symbol mit Text «Apple Health».
- Kein Google-«G». Für eine private Instanz ist das Risiko klein, bei Veröffentlichung vorher prüfen.

### 3.10 Übriges
- `ai/agent.py` und `ai/tools.py`: plattformneutral, Herkunft mitgeben, SDNN/RMSSD erklären.
- `account.py`: Export mit neuen Spalten prüfen.
- CI: Entscheiden, ob Android in GitHub Actions gebaut wird (iOS heute bewusst nicht).
- Doku: `README.md`, `ARCHITECTURE.md`, `DECISIONS.md`, `docs/SECURITY.md`, `CLAUDE.md` (Grundsatz «Native App = Health-Zugriff»).

## 4. Verteilung

Zum Veröffentlichen auf Google Play ist die Erklärung «Health apps» in der Play Console nötig, dazu Datenschutzerklärung und Data-Safety-Angaben; jeder neue Datentyp braucht eine neue Erklärung. Ob eine direkt installierte APK oder ein interner Test ohne Erklärung funktioniert, sagen die gelesenen Seiten **nicht**. Das gehört als Erstes ausprobiert.

## 5. Reihenfolge

| Schritt | Inhalt | Aufwand (grob geschätzt) |
|---|---|---|
| 0 | Machbarkeitsprobe: kleine APK liest Schritte und Schlaf auf dem echten Gerät | klein |
| 1 | Herkunft in DB und API, `OriginBadge` im Web (zeigt vorerst Apple) | mittel |
| 2 | Katalog-Mapping, Upsert und Löschen über Record-ID | mittel |
| 3 | Android-App: Anmeldung, Messwerte, Schlaf, Verlauf, Hintergrund | gross |
| 4 | Workouts und Routen, Duplikaterkennung | mittel |
| 5 | HRV RMSSD, Temperatur, Check-up/Insights/Berichte, Texte | mittel |
| 6 | Verteilung, Doku, Test mit beiden Plattformen für eine Person | klein bis mittel |

Schritt 1 ist ohne Android-Gerät umsetzbar und prüfbar.

## 6. Offene Fragen
1. Welches Android-Gerät und welche Version, welche Uhr oder Apps liefern an Health Connect?
2. Hat eine Person beide Plattformen, oder verschiedene Familienmitglieder je eine?
3. Verteilung nur privat (APK) oder über Google Play?
4. Logos: offizielle Markenzeichen oder neutrale Symbole mit Namen?

## Quellen
- https://developer.android.com/health-and-fitness/health-connect/data-types
- https://developer.android.com/health-and-fitness/health-connect/sync-data
- https://developer.android.com/health-and-fitness/health-connect/publish
- https://developer.android.com/health-and-fitness/health-connect/get-started
- https://developer.android.com/health-and-fitness/health-connect/ui/guidelines
- https://developer.apple.com/design/human-interface-guidelines/healthkit (nur über Suchtreffer gesichtet)
- https://developer.apple.com/licensing-trademarks/works-with-apple-health/ (nur über Suchtreffer gesichtet)

Die Angaben zu Sauerstoffsättigung/Körperfett, Schlafphasen, Hauttemperatur, Ruheenergie, Distanz und HRV stammen aus meinem Kenntnisstand der API und sind bei der Umsetzung gegen die Referenz zu prüfen.
