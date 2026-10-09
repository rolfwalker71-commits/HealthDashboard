# Tests

| Bereich | Wo | Status |
|---|---|---|
| API: Auth, Einladungen, Sitzungen, Geräte, Rollen, Rate-Limit, Passwort | `services/api/tests/test_auth.py` | Geschrieben, **noch nicht ausgeführt** (läuft in CI) |
| Migration entspricht Modell | `services/api/tests/test_migrations.py` | Geschrieben, noch nicht ausgeführt |
| Docker-Build, GHCR-Publishing | `.github/workflows/docker-build.yml` | Noch nicht ausgeführt |
| Compose-Deployment | manuell auf Proxmox | Offen |
| iOS-Tests | lokal mit Xcode | Ab Phase 2 |

Alle Tests verwenden synthetische Daten. `TEST_DATABASE_URL` wählt PostgreSQL, sonst SQLite.
Wichtig: Einträge hier werden erst auf «bestanden» gesetzt, nachdem sie tatsächlich gelaufen sind.
