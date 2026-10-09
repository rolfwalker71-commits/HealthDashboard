# Fortschritt

**Architektur-Nachtrag 09.10.2026 übernommen:** Native iOS-App = HealthKit (schlank), Web-PWA = alle Analysen. Siehe DECISIONS 12–15.

Stand: 09.10.2026

## Phase 1 – Fundament (in Arbeit)

Erledigt (Code vorhanden):
- Monorepo-Struktur, iOS-Projekt nach `apps/ios/` verschoben
- FastAPI: Login, Refresh-Rotation mit Wiederverwendungserkennung, Logout, Einladungen, Passwortwechsel, Admin-Reset,
  Geräte- und Sitzungsverwaltung, Admin-API, Bootstrap-Administrator, Rate-Limiting, Audit-Log
- Alembic-Migration 0001, Worker mit Wartungsjob
- Dockerfiles (api, worker, web), `docker-compose.yml`, `scripts/deploy.sh`, `.env.example`
- GitHub-Actions-Pipeline: Tests (SQLite+PostgreSQL), pip-audit, Build `linux/amd64`, Trivy, Push nach GHCR

**Noch nicht verifiziert:** Nichts wurde bisher ausgeführt (lokal weder Python 3.13 noch Docker). Erster CI-Lauf
steht aus; Fehler daraus werden behoben, bevor Phase 2 beginnt.

Offen in Phase 1: Lockfile für Python-Abhängigkeiten, PostgreSQL-Backup-Skript (Phase 6), Anbindung Familienfreigaben (Phase 2+).

## Nächster Schritt
Push, CI-Lauf prüfen, Fehler beheben; danach Phase 2 (HealthKit-Datenkatalog und iOS-App).
