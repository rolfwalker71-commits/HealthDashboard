# Tests

Stand: 09.10.2026. Lokal ausgeführt (Python 3.13 per uv): 78 Backend-Tests, Ruff; 30 Web-Unit-Tests, 30 Web-E2E-Tests (Playwright, Desktop und iPhone-Ansicht); 93 Swift-Tests (`swift test`), Simulator-Build. In GitHub Actions läuft zusätzlich PostgreSQL und der Image-Scan.

| Bereich | Wo | Status |
|---|---|---|
| API: Auth, Einladungen, Sitzungen, Geräte, Rollen, Rate-Limit, Passwort (25 Tests) | `services/api/tests/test_auth.py` | **Bestanden** in CI auf SQLite und PostgreSQL 17 (PostGIS) |
| Migration entspricht Modell | `services/api/tests/test_migrations.py` | **Bestanden** (SQLite und PostgreSQL) |
| Linting (Ruff) | CI | **Bestanden** |
| Abhängigkeits-Audit (`pip-audit`) | CI | **Bestanden** |
| Image-Scan (Trivy, CRITICAL) für api, worker, web | CI | **Bestanden** (Web-Image brauchte `apk upgrade` wegen OpenSSL-CVE) |
| Docker-Build `linux/amd64` und Veröffentlichung nach GHCR | CI | **Bestanden** (`latest` und `sha-<commit>`) |
| Compose-Deployment auf Proxmox, `scripts/deploy.sh` | manuell | **Noch nicht getestet** |
| Image startet mit echter Konfiguration (Healthchecks) | manuell auf Proxmox | **Noch nicht getestet** |
| iOS Health Sync: Unit-Tests (Sync-Logik, Warteschlange, Anker) | lokal mit Xcode | Ab Phase 2 |
| Web-PWA: Komponenten-, E2E- und PWA-Tests (Manifest, Offline, kein Cache von API-Daten) | CI (Playwright) | Ab Phase 3 |
| Backup/Restore, Löschung, Mandantentrennung bei Gesundheitsdaten, KI-Tool-Calling | CI/manuell | Ab Phase 2–6 |

Alle Tests verwenden synthetische Daten. `TEST_DATABASE_URL` wählt PostgreSQL, sonst SQLite.
Einträge werden erst auf «Bestanden» gesetzt, nachdem sie tatsächlich gelaufen sind.

Lehren aus dem ersten CI-Lauf: Das PostGIS-Image enthält eigene Tabellen; der Migrationstest vergleicht deshalb
nur Tabellen aus unserem Modell.
