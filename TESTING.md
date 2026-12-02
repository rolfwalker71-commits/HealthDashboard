# Tests

**02.12.2026 (Android, Herkunft):** 270 Backend-Tests auf PostgreSQL 17 bestanden (Stand vor der letzten Änderung an der Herkunftsangabe, danach 33 betroffene Tests auf SQLite), Ruff; 112 Web-Unit-Tests, Typprüfung; 8 Android-Unit-Tests; Emulator Android 16: Anmeldung, Freigaben, Synchronisation (71 Einträge, zweiter Lauf 0), Release-APK ohne Duplikate; Web-Anzeige im Browser geprüft. Playwright lokal **nicht** gelaufen (Browser nicht installiert). Kein echtes Android-Gerät.

Stand: 10.10.2026. Lokal ausgeführt (Python 3.13 per uv): 235 Backend-Tests bestanden, 5 übersprungen (SQLite; PostgreSQL 17 mit RLS ausser Reichweite dieses Laufs), Ruff; 95 Web-Unit-Tests, 94 Web-E2E-Läufe (47 Tests je Desktop und iPhone-Ansicht, Playwright); Swift-Tests unverändert (99, Stand 09.10.2026).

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

Hinweis E2E: Startet Playwright den Server selbst (`npm run build && npm run preview`), können parallele Läufe den Server verlieren (ERR_CONNECTION_REFUSED). Lokal Server vorher mit `npm run preview` starten.
