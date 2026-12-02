# Fortschritt

**Architektur-Nachtrag 09.10.2026 übernommen:** Native iOS-App = HealthKit (schlank), Web-PWA = alle Analysen. Siehe DECISIONS 12–15.

**Android (02.12.2026):** App `apps/android/` (Health Connect), Herkunftsanzeige in Web und Berichten. Offen: Test auf echtem Gerät, RMSSD in Tagesform/Check-up/Berichten.

Stand: 10.10.2026 (Phase 5 und 6 abgeschlossen, CI komplett grün (Lauf #24); Design «Farbfelder», Erklärungen und Coach lokal geprüft)

## Phase 5 – KI, Berichte, Benachrichtigungen, Ziele, Freigaben (abgeschlossen)

Verifiziert lokal am 09.10.2026: KI-Gateway (OpenAI, Anthropic, Ollama) mit Agent-Schleife, festen Werkzeugen, widerruflicher Zustimmung und Admin-Panel (`docs/AI.md`); Berichte als PDF/CSV/JSON mit Zeitplänen; Benachrichtigungen mit Glocke; Ziele; Web Push (VAPID) über den Service Worker `sw.ts` (`docs/REPORTS_NOTIFICATIONS.md`); Familienfreigaben. Alembic-Zweige 0005/0006/0007 sind mit 0008 zusammengeführt, 0009 aktiviert Row-Level-Security (Richtlinie je Benutzertabelle, Test gegen PostgreSQL). Datenexport und Kontolöschung decken die neuen Tabellen ab; Geheimnisse (KI-Schlüssel, Push-Abonnements) stehen nicht im Export.

Nicht getestet: echte KI-Anbieter, Web Push auf einem echten iPhone, Apple Karten mit echtem Schlüssel.

## Ausbau nach v1.0.0 (09.10.2026)

- **Design:** Grafana-artige Oberfläche, Farbkonzept je Gesundheitsbereich (`apps/web/src/lib/colors.ts`), Zahlen in Dosis ExtraBold (lokal eingebunden), weiche monotone Kurven, Skelett-Lader, Kartenhöhe 60 % des Fensters.
- **Neue Funktionen:** Tagesform (0–100 gegen den eigenen 28-Tage-Schnitt), Wochenrückblick (Karte und Mitteilung montags ab 07:00), Vergleich mit der Vorperiode und globaler Zeitraum im Dashboard, Dashboard-Vorlagen, Kalender-Heatmap, Richtwertbänder und Ausreisser-Markierung, Notizen/Ereignisse in Diagrammen, Trainingsbelastung (Schätzung), automatisch gefundene Zusammenhänge, Familienübersicht, KI-Schnellfragen, CSV-Export je Messgrösse. Doku: `docs/INSIGHTS.md`.
- **iOS:** Onboarding in drei Schritten, Home-Bildschirm-Widget (nur Status, keine Gesundheitswerte), korrigierte Mitteilung bei ausbleibendem Sync (48 h), Sync erst nach der Health-Freigabe, gesperrte Health-Datenbank (HKError 6) wird zurückgestellt.
- **Nicht umgesetzt:** Apple-Watch-Komplikation (braucht eigenes watchOS-Target und eigene App-ID, ohne Gerät nicht prüfbar), Teilen-Link für Berichte (sicherheitsrelevant), 2FA/Passkeys und Offsite-Backup (vom Nutzer zurückgestellt).

## Design «Farbfelder», Erklärungen und Coach (10.10.2026)

- **Oberfläche:** Entwurf C umgesetzt (Farbfelder, Pillen-Navigation, Fly-in von rechts), Zahlen in Big Shoulders Display, Text in Hanken Grotesk. Dunkelmodus und Smartphone-Ansicht geprüft.
- **Gesundheit:** Verläufe in allen Kacheln und Zeilen, gemeinsame Zeitachse, «Heute ungewöhnlich», Fly-in mit Details. Neuer Sammelabruf `GET /data/sparklines`.
- **Erklärungen:** Lexikon für 12 Kategorien, 176 Messgrössen und 8 Begriffe (de/en), im Fly-in, auf der Detailseite und hinter jedem «?».
- **Coach:** Persona des KI-Agenten mit Kontext; drei neue Werkzeuge (Tagesform, Trainingsbelastung, Wochenrückblick). Doku: `docs/UI.md`, `docs/AI.md`.
- **Geprüft:** 235 Backend-Tests (5 übersprungen), Ruff; 95 Web-Unit-Tests, 94 E2E-Läufe (47 je Desktop und iPhone-Ansicht).
- **Nicht geprüft:** Coach mit echtem KI-Anbieter (Qualität der Antworten, Werkzeugaufrufe), Erklärtexte durch eine Fachperson (Richtwerte siehe `docs/UI.md`), iPad/Tablet-Breiten ausserhalb der Playwright-Geräte.

## Check-up und proaktiver Coach (11.10.2026)

- **Check-up:** `GET /insights/checkup` wertet 26 nicht sensible Messwerte und die Trainingsbelastung bereichsübergreifend aus (Entwicklungen, Richtwerte, Muster wie «Erholungslücke», Ereignisse, Datenlücken) mit Schweregrad, Belegen und Hilfestellungen. Regelbasiert, ohne KI-Anbieter. Doku: `docs/INSIGHTS.md`, Entscheidung 43.
- **Coach:** neues Werkzeug `get_health_checkup`, Prompt für den proaktiven Check-up («Wie geht es mir?»); Dashboard-Karte «Check-up» mit Sprung in den Coach.
- **Mitteilung:** Art `checkup` (Worker stündlich, ab 08:00 Ortszeit, gebündelt, einmal je Tag, Wartezeit je Befund, ohne Messwerte). Der Text ist ein fester Baustein, kein KI-Text. Doku: `docs/REPORTS_NOTIFICATIONS.md`, Entscheidung 44.
- **Geprüft:** 261 Backend-Tests (6 übersprungen), Ruff; 105 Web-Unit-Tests, 110 E2E-Läufe (SQLite, Playwright); Grafiken per Screenshot gesichtet.
- **Nicht geprüft:** Qualität der Coach-Antworten und des KI-Berichts mit echtem KI-Anbieter; ob der Coach die Marker sinnvoll setzt; Richtwerte und Hilfetexte durch eine Fachperson; Web Push des Check-ups auf einem echten Gerät; echte Aufrufe an Google Cloud Text-to-Speech und die voreingestellten Stimmennamen; echte Browser-Stimmen (Tests nutzen eine Attrappe), iOS-Safari-Verhalten der Sprachausgabe.
- **KI-Bericht:** Art `checkup_report` (Opt-in) lässt die KI den Check-up als kurzen persönlichen Bericht formulieren, mit festem Text als Rückfall. Doku: `docs/AI.md`, Entscheidung 45.
- **Coach:** fünf Erklärgrafiken per Marker (Entscheidung 46), animierte Figur und Vorlesen über die Browser-Stimme (Entscheidung 47). Doku: `docs/UI.md`.
- **Cloud-Stimme:** Opt-in mit Google Cloud Text-to-Speech (Chirp 3 HD), Schlüssel in der Administration, Zustimmung je Person, Monatslimit, Rückfall auf die Browser-Stimme. Doku: `docs/AI.md`, Entscheidung 48. Migration `0011`.
- **Behoben:** Die Schlafphasen in der Nachtansicht blieben leer, weil der Diagrammtyp «custom» in `Chart.tsx` nicht registriert war; E2E-Test prüft jetzt Pixel.
- **Nicht umgesetzt:** Lippensynchronisation, Eingabe per Sprache.

## Phase 3 – Web-PWA (abgeschlossen)

Verifiziert am 09.10.2026: React/Vite/Tailwind-PWA mit Anmeldung (Refresh-Token als HttpOnly-Cookie, Access-Token nur im Arbeitsspeicher), konfigurierbarem Dashboard (Widgets hinzufügen, entfernen, per Ziehen sortieren, Grösse ändern, mehrere Dashboards), Gesundheitsdaten (Liste, Detail, Statistik), Einstellungen (Profil, Geräte, Synchronisation, Sicherheit, Datenschutz, Administration), Dark/Light, de-CH/en, mobiler Tab-Leiste und Desktop-Seitenleiste, Offline-Hinweis, Update-Erkennung und optionalem Offline-Speicher (Opt-in, bei Abmeldung gelöscht). Service Worker cached nur statische Dateien, nie `/api`.

Tests: Unit-Tests (Vitest), End-to-End (Playwright, Desktop und iPhone-Ansicht, API gemockt), Backend-Tests für Aggregation, Daten-API, Dashboards und Cookie-Anmeldung.

## Phase 4 – Erweiterte Analysen und Spezialadapter (abgeschlossen)

Backend: Workouts mit Statistiken, GPS-Routen (in Blöcken, idempotent), Aktivitätsringe, EKG, Schlafanalyse (überlappende Quellen nicht doppelt gezählt, Nächte/Nickerchen, Regelmässigkeit), Pulszonen, Splits, Höhenprofil, Vergleich, Mehrfachreihen, Statistik/Trend, Korrelation (Pearson/Spearman, p-Wert, Hinweis «keine Kausalität»), CSV/JSON-Export. Web: Aktivitäten mit Karte (MapLibre), Höhen-/Geschwindigkeits-/Pulsprofil, Vergleich, Schlaf, Analysen, neue Widgets. iOS: Adapter für Workouts, Routen, EKG und Aktivitätsringe.

Geprüft: 78 Backend-Tests, 30 Web-Unit-Tests, 30 Web-E2E-Tests, 93 Swift-Tests, Simulator-Build. Nicht geprüft: echte HealthKit-Daten und Geräte, Karte mit echten Kacheln, Background Delivery.
Nicht unterstützt in V1 (dokumentiert in `docs/HEALTHKIT_COMPATIBILITY.md`): Herzschlagserien, Audiogramme, Gemütszustand, Eigenschaften (Geburtsdatum usw.). Klinische Daten bleiben lokal.

## Phase 2 – Health Sync App (iOS) und Sync-Backend (abgeschlossen)

Verifiziert am 09.10.2026:
- Backend: Sync-API (idempotente Batches, Dedup über HealthKit-UUID, Löschungen, Anker pro Gerät und Typ, Fehlerberichte), versionierter Datenkatalog mit 193 Typen (`packages/health-catalog`) – Tests in CI grün.
- iOS: Paket `HealthSyncKit` (`swift test`: 50 von 50 bestanden), App-Build für den Simulator ohne Fehler und Warnungen (Swift 6, iOS 17).
- Die App zeigt nur Synchronisation, Berechtigungen, Geräte und Einstellungen (keine Analysen).

**Nicht getestet:** echtes iPhone, echte HealthKit-Daten, Background Delivery und BGTasks, Berechtigungsdialog, Anmeldung gegen einen echten Server. Adapter-Typen (Workouts, Routen, EKG usw.) folgen in Phase 4; klinische Daten bleiben bewusst lokal.

Bekannte Einschränkung: Jede Neuanmeldung registriert ein neues Gerät; nach Neuinstallation läuft der Import erneut, der Server dedupliziert.

## Phase 1 – Infrastruktur (abgeschlossen bis auf Deployment-Test)

Erledigt und in CI verifiziert (Lauf #7, 09.10.2026):
- Monorepo-Struktur, iOS-Projekt unter `apps/ios/`
- FastAPI: Login, rotierende Refresh-Tokens mit Wiederverwendungserkennung, Logout, Einladungen, Passwortwechsel,
  Admin-Reset, Geräte-/Sitzungsverwaltung, Admin-API, Bootstrap-Administrator, Rate-Limiting, Audit-Log
- Alembic-Migration 0001, Worker mit Wartungsjob
- 26 Tests grün (SQLite und PostgreSQL), Ruff, pip-audit, Trivy
- Images `health-api`, `health-worker`, `health-web` (nur `linux/amd64`) nach GHCR veröffentlicht

**Noch nicht verifiziert:** `docker compose up` und `scripts/deploy.sh` auf dem Proxmox-LXC; Pull aus GHCR
(Pakete sind standardmässig privat: entweder auf «public» stellen oder auf dem LXC `docker login ghcr.io`).

Offen: Lockfile für Python-Abhängigkeiten, Backup-Skript (Phase 6), Web-Image ist nur Platzhalter bis Phase 3.

## Nächster Schritt
Tag `v1.0.0` gesetzt. Jetzt Deployment auf dem echten Proxmox-LXC und Test mit einem echten iPhone.
