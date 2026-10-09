# Fortschritt

**Architektur-Nachtrag 09.10.2026 übernommen:** Native iOS-App = HealthKit (schlank), Web-PWA = alle Analysen. Siehe DECISIONS 12–15.

Stand: 09.10.2026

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
Phase 2 – Health Sync App: Backend-Ingest (`health_samples`, `sync_*`, Dedup) und schlanke SwiftUI-App
(Anmeldung, Berechtigungen, Import, Synchronisationsmonitor, Geräte, Einstellungen).
