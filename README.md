# Health Analytics Platform

Selbst gehostete Plattform zur Erfassung, Synchronisation, Visualisierung und Analyse persönlicher Gesundheitsdaten aus Apple HealthKit für mehrere Familienmitglieder.

**Prinzip: Native Apps = Gesundheitsspeicher des Telefons (iOS: HealthKit, Android: Health Connect). Web-PWA = alles andere.**

| Teil | Aufgabe |
|---|---|
| **Health Sync** (iOS, SwiftUI) | Schlanke App: Anmeldung, HealthKit-Berechtigungen, historischer Import, laufende Synchronisation, Synchronisationsmonitor, Geräte, Einstellungen. Keine Analysen. |
| **Web-PWA** (React) | Dashboards mit Widgets, Gesundheitsdaten, Aktivitäten mit Karte, Schlaf, Analysen, KI-Assistent, Berichte, Benachrichtigungen, Ziele, Familienfreigaben, Administration. Installierbar auf iPhone, iPad und Desktop. |
| **API** (FastAPI) | REST-API, Authentifizierung, Synchronisation, Aggregation, Analysen, KI-Gateway, Berichte. |
| **Worker** | Wartung, geplante Berichte, Zielauswertung, Hinweise, Web Push. |
| **PostgreSQL + PostGIS, Redis** | Daten, Warteschlangen. Nur im internen Docker-Netz. |

Status und offene Punkte: [PROGRESS.md](PROGRESS.md) · Plan: [IMPLEMENTATION_PLAN.md](IMPLEMENTATION_PLAN.md) · Architektur: [ARCHITECTURE.md](ARCHITECTURE.md) · Entscheidungen: [DECISIONS.md](DECISIONS.md) · Tests: [TESTING.md](TESTING.md)

## Dokumentation

| Thema | Datei |
|---|---|
| Server einrichten, aktualisieren, Rollback | [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) |
| Sicherung und Wiederherstellung | [docs/BACKUP.md](docs/BACKUP.md) |
| Sicherheit und Datenschutz | [docs/SECURITY.md](docs/SECURITY.md) |
| HealthKit-Kompatibilitäts- und Berechtigungsmatrix | [docs/HEALTHKIT_COMPATIBILITY.md](docs/HEALTHKIT_COMPATIBILITY.md) |
| KI-Integration | [docs/AI.md](docs/AI.md) |
| Oberfläche, Erklärungen und Coach | [docs/UI.md](docs/UI.md) |
| Berichte, Benachrichtigungen, Push | [docs/REPORTS_NOTIFICATIONS.md](docs/REPORTS_NOTIFICATIONS.md) |
| Karten (Apple Karten / OpenStreetMap) | [docs/MAPS.md](docs/MAPS.md) |
| Leistungsmessung | [docs/PERFORMANCE.md](docs/PERFORMANCE.md) |
| Lokale Demo mit synthetischen Daten | [docs/DEMO.md](docs/DEMO.md) |
| Android-App bauen, signieren, veröffentlichen | [apps/android/README.md](apps/android/README.md) |
| iOS-App bauen und signieren | [apps/ios/README.md](apps/ios/README.md) |

## Repository

| Pfad | Inhalt |
|---|---|
| `apps/ios/` | iOS-App «Health Sync» und Swift-Paket `HealthSyncKit` (lokal mit Xcode gebaut, **nicht** in CI) |
| `apps/android/` | Android-App «Health Sync» (Kotlin, Compose, Health Connect), lokal mit Gradle gebaut, **nicht** in CI |
| `apps/web/` | Web-PWA (React, TypeScript, Vite, Tailwind, ECharts, MapLibre/MapKit JS) |
| `services/api/` | FastAPI, Worker (`health_api/worker.py`), Alembic-Migrationen, Tests |
| `packages/health-catalog/` | Versionierter HealthKit-Datenkatalog (Quelle der Wahrheit) |
| `infrastructure/` | Dockerfiles, Nginx, PostgreSQL-Rollen, Backup |
| `scripts/` | `deploy.sh`, `backup-now.sh`, `restore.sh`, Demo-Daten |
| `.github/workflows/docker-build.yml` | Tests, Prüfungen, Bauen und Veröffentlichen der Images (nur `linux/amd64`) |

## Arbeitsweise und Regeln

- **Docker nur auf dem Server:** Images baut ausschliesslich GitHub Actions (`linux/amd64`) und veröffentlicht sie nach GHCR; Proxmox lädt sie nur. Die iOS-App wird nie in CI gebaut, sondern lokal mit Xcode.
- **Sprache und Format:** Deutsch (Schweiz) und Englisch; nie «ß». Anzeige `dd.MM.yyyy HH:mm` (24 h), Zahlen nach Schweizer Konvention; intern ISO 8601 in UTC.
- **Daten gehören den Benutzern:** Standardmässig privat, Freigaben nur explizit und widerrufbar, Administratoren sehen keine Gesundheitsdaten, KI ist optional und aus.
- Keine echten Gesundheitsdaten im Repository oder in CI; Tests und Demo verwenden synthetische Daten.

## Lokal entwickeln

```bash
# Backend (Python ≥ 3.13)
cd services/api && python3.13 -m venv .venv && . .venv/bin/activate
pip install -e ".[dev]" && ruff check . && pytest
# gegen PostgreSQL:  TEST_DATABASE_URL=postgresql+asyncpg://user:pw@localhost/test pytest

# Web
cd apps/web && npm ci && npm run typecheck && npm test && npx playwright install chromium && npx playwright test

# iOS (Swift-Paket und App, Xcode)
cd apps/ios/HealthSyncKit && swift test
```

Eine lauffähige Demo mit synthetischen Daten: [docs/DEMO.md](docs/DEMO.md).
