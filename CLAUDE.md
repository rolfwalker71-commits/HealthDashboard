# CLAUDE.md

Diese Datei gibt Claude Code (claude.ai/code) Hinweise für die Arbeit mit dem Code in diesem Repository.

Selbst gehostete Health-Analytics-Plattform für mehrere Familienmitglieder. Monorepo mit schlanker iOS-App «Health Sync» (SwiftUI, nur HealthKit-Anbindung), Web-PWA (React, TypeScript, Vite, Tailwind, ECharts, MapLibre) und Backend (FastAPI, SQLAlchemy 2 async, Alembic, arq-Worker, PostgreSQL 17 + PostGIS, Redis). Dazu die Android-App «Health Sync» (Kotlin, Compose, Health Connect) in `apps/android/`. Grundsatz: **Native Apps = Health-Zugriff, Web-PWA = alles andere.**

## Befehle

```bash
# Backend (Python >= 3.13)
cd services/api && python3.13 -m venv .venv && . .venv/bin/activate
pip install -e ".[dev]" && ruff check . && pytest
TEST_DATABASE_URL=postgresql+asyncpg://user:pw@localhost/test pytest   # gegen PostgreSQL statt SQLite

# Web-PWA
cd apps/web && npm ci
npm run dev            # Vite (Port 5173)
npm run typecheck && npm test           # tsc + Vitest
npx playwright install chromium   # einmalig
npx playwright test    # E2E (API gemockt); baut und startet die PWA selbst auf Port 4173. Ein dort bereits laufender Server wird wiederverwendet (evtl. alter Build)

# iOS
cd apps/ios/HealthSyncKit && swift test
cd apps/ios && xcodebuild -project HealthDashboard.xcodeproj -scheme HealthDashboard \
  -destination 'platform=iOS Simulator,name=iPhone 17' build

# Android (Details: apps/android/README.md)
cd apps/android && ./gradlew testDebugUnitTest assembleDebug

# Deployment auf dem Proxmox-LXC (zieht nur Images aus GHCR, baut nichts)
scripts/deploy.sh            # oder: scripts/deploy.sh <IMAGE_TAG>
scripts/backup-now.sh
scripts/restore.sh backups/dumps/<datei>.dump
```

Einzelne Tests:

```bash
pytest tests/test_sync.py -k <name>                       # in services/api
npx vitest run src/components/SleepHypnogram.test.ts      # in apps/web
npx playwright test e2e/sleep.spec.ts --project=desktop   # in apps/web; Projekte: desktop, iphone
swift test --filter SyncEngineTests                       # in apps/ios/HealthSyncKit
```

Lokal starten: Vite leitet `/api` an `localhost:8000` weiter. Backend mit SQLite und ohne Redis: siehe `docs/DEMO.md`.

Demo mit synthetischen Daten: `docs/DEMO.md` (`scripts/seed_demo.py`).

## Architektur

- **Datenfluss:** HealthKit → Health Sync (iOS) → `POST /api/v1/sync/...` (idempotente Batches mit `batch_id`, Dedup per `hk_uuid`, Anker pro Gerät und Typ erst nach Serverbestätigung) → FastAPI → PostgreSQL. Browser/PWA → Nginx (`web`-Container) → `/api` → FastAPI. Worker (`health_api/worker.py`, arq über Redis): Wartung, geplante Berichte, Ziele, Check-up, Web Push.
- **`services/api/health_api/`:** `routers/` (REST), `models*.py`/`schemas*.py` je Bereich (KI, Berichte, Notify, Sharing, Insights), `ai/` (Gateway OpenAI/Anthropic/Ollama mit Agent-Schleife und Werkzeugen), `reporting/`, `notify/`, `rls.py` (Row-Level-Security; API verbindet als eingeschränkte Rolle `health_app`), `account.py` (Export/Kontolöschung; `SKIP_TABLES`, `SECRET_COLUMNS` bei neuen Tabellen pflegen). Migrationen in `services/api/alembic/versions/` (fortlaufend `00NN_*.py`).
- **`packages/health-catalog/`:** Quelle der Wahrheit für HealthKit-Typen sind die Tabellen in `generate.py`. `python3 packages/health-catalog/generate.py` erzeugt vier identische `catalog.json` (im Paket, in `services/api/health_api/data/`, in den iOS-Ressourcen, in den Android-Assets), nie von Hand ändern; `--check` prüft alle vier; `HEALTH_CONNECT` in `generate.py` und `Mapping.kt` müssen zusammenpassen. Danach `matrix.py` für `docs/HEALTHKIT_COMPATIBILITY.md` ausführen.
- **iOS:** `HealthDashboard.xcodeproj` (App-Target, synchronisierte Gruppe `HealthDashboard/`, Widget `HealthSyncWidget`), gesamte testbare Logik im lokalen Paket `HealthSyncKit` (`SyncEngine`, `SyncStore`, `APIClient`, `HealthKitService` mit Adaptern für Workouts, Routen, EKG, Aktivitätsringe).
- **Web:** `apps/web/src/` mit `pages/`, `components/`, `lib/` (`api.ts`, `auth.tsx`, `format.ts`, `colors.ts`), `i18n/` (de/en, je Bereich eigene JSON), Service Worker `sw.ts` (cached nur App-Shell, nie API-Antworten). Build-Zeitpunkt via `__APP_BUILD__` in `vite.config.ts`.
- **Infrastruktur:** `infrastructure/docker/` (api-, worker-, web-Dockerfile), `infrastructure/nginx/web.conf` (CSP), `infrastructure/postgres/` (Rollen), `infrastructure/backup/` (Backup/Restore-Selbsttest). `docker-compose.yml` darf keine `build:`-Anweisungen enthalten.

## Regeln über mehrere Dateien

- **Schemaänderungen:** immer mit Migration; Tests bauen das Schema über Alembic auf, und `test_migration_matches_models` verlangt exakte Übereinstimmung mit den Modellen.
- **Neue Tabelle mit `user_id`:** Die Migration muss `policy_sql()` anwenden (Vorlage `0010_annotations.py`), oder die Tabelle kommt begründet in `RLS_EXEMPT`. Geprüft wird das nur gegen PostgreSQL (`test_rls_postgres.py` wird mit SQLite übersprungen).
- **Freigaben:** Lese-Endpunkte für teilbare Daten nutzen `data_scope` (`sharing.py`) und prüfen die Kategorie (`scope.require…`). Im Web muss der Pfad in `OWNER_PATHS` (`lib/api.ts`) stehen, sonst zeigt «Daten von …» die eigenen Daten.
- **Herkunft:** `origin` setzt der Server aus der Geräteplattform (`origin.py`). Neue Leseendpunkte liefern `origins`; Trainings immer über `merge_workouts` lesen. Web zeigt sie mit `OriginBadge`.
- **Plattform-Schalter:** Die Web-App sendet `X-Data-Platform`; `platform_filter.py` filtert damit alle ORM-Abfragen der Lese-Auswertungen (neue Präfixe dort eintragen). Core-Abfragen (`select(Table.c…)`) und Schreibzugriffe werden nicht gefiltert. `daily_aggregates.scope`: «all», bei zwei Plattformen an einem Tag zusätzlich je Plattform; nie ohne den ORM-Filter lesen.
- **i18n:** `i18n.test.ts` verlangt gleiche Schlüssel in de und en, alle im Code verwendeten Schlüssel und kein «ß».

## Konventionen

- **Docker nur auf dem Server:** Images (`health-api`, `health-worker`, `health-web`, nur `linux/amd64`) baut ausschliesslich GitHub Actions (`.github/workflows/docker-build.yml`: Tests, Ruff, pip-audit, npm audit, Trivy, Push nach GHCR mit `latest`, `sha-<commit>` und Semver-Tag bei `v*`, danach `smoke-deploy`). CI läuft nur bei Push auf `main`, bei Tags `v*` (mit Pfadfilter) oder manuell, nicht bei Pull Requests; ein erfolgreicher Lauf auf `main` veröffentlicht `latest`, also vorher lokal testen. Lokal kein Docker. Die iOS-App wird nie in CI gebaut, nur lokal mit Xcode.
- **Versionierung:** Server-Releases über Git-Tags `v*` (z. B. `v1.0.0`) → Image-Tags. iOS: `MARKETING_VERSION`/`CURRENT_PROJECT_VERSION` im Xcode-Projekt. Bundle-ID `ch.rolfwalker.healthsync`, App-Group `group.ch.rolfwalker.healthsync`, Team-ID `9XZWUZ7Z26` (automatische Signierung).
- **Secrets** nur zur Laufzeit über `.env` (Vorlage `.env.example`, z. B. `HEALTH_SECRET_KEY`, `HEALTH_APP_DB_PASSWORD`, `POSTGRES_PASSWORD`). Keine echten Gesundheitsdaten im Repo oder in CI; Tests und Demo nur synthetisch.
- **Datenschutz:** Standardmässig privat, Admins sehen keine Gesundheitsdaten, KI und Cloud-Stimme sind Opt-in, Geheimnisse nie im Datenexport.
- **Sprache:** UI Deutsch (Schweiz) und Englisch, nie «ß». Anzeige `dd.MM.yyyy HH:mm`, Zahlen Schweizer Format; intern ISO 8601 in UTC.
- **Dokumentation pflegen:** `PROGRESS.md` (aktueller Stand), `DECISIONS.md`, `TESTING.md` (nur tatsächlich gelaufene Tests als «Bestanden»), `ARCHITECTURE.md`, Fachdoku in `docs/`. `HANDOVER.md` ist eine Übergabe vom 09.10.2026 und teilweise überholt (Phase 5/6 laut `PROGRESS.md` abgeschlossen).
- Commit-Nachrichten auf Deutsch mit Bereichspräfix (`API:`, `Web:`, `API+Web:`, `iOS:`).
