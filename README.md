# Health Analytics Platform

Selbst gehostete Plattform zur Erfassung, Synchronisation, Visualisierung und Analyse persönlicher
Gesundheitsdaten aus Apple HealthKit: schlanke native iOS-App «Health Sync» (nur HealthKit-Anbindung), vollständige Web-PWA (Dashboards, Analysen, KI, Berichte), REST-API, PostgreSQL, optionale KI.

**Prinzip: Native iOS-App = HealthKit. Web-PWA = alles andere.**

Status und nächste Schritte: [PROGRESS.md](PROGRESS.md). Plan: [IMPLEMENTATION_PLAN.md](IMPLEMENTATION_PLAN.md).

## Struktur

| Pfad | Inhalt |
|---|---|
| `apps/ios/` | Schlanke native SwiftUI-App «Health Sync» (lokal mit Xcode gebaut, **nicht** in CI) |
| `apps/web/` | Web-PWA (Phase 1: Platzhalterseite, React/Vite/Tailwind ab Phase 3) |
| `services/api/` | FastAPI-Backend, Alembic-Migrationen, Tests |
| `services/worker/` | Worker-Hinweise (Code in `services/api/health_api/worker.py`) |
| `infrastructure/` | Dockerfiles, Nginx, Backup |
| `scripts/deploy.sh` | Deployment auf dem Proxmox-LXC |
| `.github/workflows/docker-build.yml` | Testet, prüft und veröffentlicht Images nach GHCR (nur `linux/amd64`) |

## Arbeitsweise

- Docker läuft **nur** auf dem Proxmox-Server und zieht fertige Images aus GHCR. Lokal wird kein Docker benötigt.
- Backend-Tests laufen in GitHub Actions (SQLite und PostgreSQL), bevor Images veröffentlicht werden.
- Die iOS-App wird lokal mit Xcode gebaut und getestet.
- Sprache: Deutsch (Schweiz) und Englisch. Kein «ß». Datum `dd.MM.yyyy HH:mm`; intern ISO 8601 in UTC.

## Lokale Backend-Entwicklung (optional, Python ≥ 3.13)

```bash
cd services/api
python3.13 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
pytest
```

Deployment: [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md).
