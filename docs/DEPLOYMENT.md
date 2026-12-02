# Deployment (Proxmox-LXC, Debian 13)

Auf dem Server wird **nichts gebaut**. Die Images `health-api`, `health-worker` und `health-web` baut ausschliesslich GitHub Actions (nur `linux/amd64`) und veröffentlicht sie nach GHCR. Der LXC lädt sie nur.

## Datenbank nicht migriert

Werden nur die Images neu gezogen (`docker compose up -d`), fehlen die Migrationen. `GET /api/health` antwortet dann mit HTTP 503 und `schema_outdated`, der API-Container gilt als «unhealthy», und im Protokoll steht «Datenbank nicht migriert». Behebung: `git pull`, dann `scripts/deploy.sh`.

## Einmalig einrichten

1. **LXC** mit aktivierten Features `nesting=1` (und bei Bedarf `keyctl=1`); Docker Engine mit Compose-Plugin installieren.
2. **Repository klonen:** `git clone https://github.com/rolfwalker71-commits/HealthDashboard && cd HealthDashboard`
3. **Zugriff auf GHCR:** Die Pakete sind standardmässig privat. Entweder in GitHub unter *Packages → Paket → Package settings* auf «public» stellen, oder auf dem LXC `docker login ghcr.io` mit einem Token mit `read:packages`.
4. **Konfiguration:** `cp .env.example .env` und ausfüllen (Datei **nie** committen, in einem Passwortmanager sichern):

   | Variable | Bedeutung |
   |---|---|
   | `GHCR_OWNER`, `IMAGE_TAG` | Besitzer der Images; `latest`, `1.0.0` (Image-Tags ohne «v»; das Git-Tag heisst `v1.0.0`) oder `sha-<commit>` (produktiv besser `sha-…` oder `1.0.0`) |
   | `POSTGRES_PASSWORD` | `openssl rand -base64 24` |
   | `HEALTH_APP_DB_PASSWORD` | Passwort der eingeschränkten API-Rolle: `openssl rand -hex 24` |
   | `HEALTH_SECRET_KEY` | `openssl rand -base64 48`. **Nicht ändern** und separat sichern: davon hängen verschlüsselte Werte ab |
   | `HEALTH_BOOTSTRAP_ADMIN_EMAIL`, `…_PASSWORD` | Erster Administrator (nur beim allerersten Start; danach aus der `.env` entfernen) |
   | `WEB_PORT` | Port, auf den Nginx Proxy Manager weiterleitet (Standard 8080) |
   | `HEALTH_MAPKIT_*` | Optional, Apple Karten: `docs/MAPS.md` |
   | `BACKUP_RETENTION_DAYS`, `BACKUP_TIME` | Optional (90 Tage, `0230`) |

5. **Nginx Proxy Manager:** Proxy-Host auf `http://<LXC-IP>:8080`, Zertifikat (Let's Encrypt), «Force SSL», «Websockets». **HTTPS mit gültigem Zertifikat ist Pflicht:** PWA-Installation, Service Worker, Web Push und die Cookie-Anmeldung funktionieren nur darüber.
6. **Erster Start:** `scripts/deploy.sh`. Der erste Administrator entsteht aus den `HEALTH_BOOTSTRAP_ADMIN_*`-Werten; danach diese beiden Zeilen aus der `.env` löschen. Weitere Personen lädt die Administration unter *Einstellungen → Administration* ein; Familien dort anlegen und Personen zuordnen.

Im Stack laufen: `db` (PostgreSQL 17 + PostGIS, Volume `pgdata`), `redis`, `api`, `worker`, `web` (Nginx, einziger veröffentlichter Port) und `backup`. Datenbank und Redis sind nur im internen Docker-Netz erreichbar.

## Aktualisieren

```bash
git pull
scripts/deploy.sh            # oder: scripts/deploy.sh 1.0.0
```

`deploy.sh`: Konfiguration prüfen (keine `build:`-Anweisungen) → Images aus GHCR laden → Datenbank starten → **Sicherung `pre-deploy`** → Migrationen ausführen → Container aktualisieren → Healthchecks auswerten → Status anzeigen. Nichts wird automatisch ausgerollt; ein erfolgreicher Build ändert den Server nicht.

## Rollback

Ein Image-Rollback ist nur sicher, wenn die zuletzt angewendete Migration abwärtskompatibel war.

1. Logs ansehen: `docker compose logs --tail=100 api`.
2. **Nur Code-Fehler, keine Schemaänderung:** `scripts/deploy.sh <vorheriger-tag>`.
3. **Mit Schemaänderung:** Zuerst die Sicherung `pre-deploy` zurückspielen (`scripts/restore.sh backups/dumps/health-…-pre-deploy.dump`), dann den vorherigen Tag deployen. Dabei gehen Daten verloren, die seit der Sicherung entstanden sind.

Sicherung und Wiederherstellung im Detail: `docs/BACKUP.md`.

## Betrieb

- Status: `docker compose ps`, Gesundheit: `curl http://127.0.0.1:8080/api/health`.
- Logs: `docker compose logs -f api worker`. Logs enthalten keine Gesundheitsdaten.
- Sicherungen kontrollieren: `tail backups/backup.log` (sollte täglich «Sicherung fertig» und sonntags «RESTORE-TEST OK» enthalten).
- Datenbank-Konsole (Besitzerrolle): `docker compose exec db psql -U "$POSTGRES_USER" "$POSTGRES_DB"`.
- Aufräumen alter Sitzungen/Einladungen und die geplanten Berichte erledigt der Worker.

## Prüfungen

CI (`.github/workflows/docker-build.yml`) testet vor jeder Veröffentlichung: Backend (SQLite und PostgreSQL), Web (Unit und End-to-End), Backup/Restore, Abhängigkeiten, Image-Scan (Trivy) und startet nach dem Bauen den **vollständigen Stack** aus den veröffentlichten Images mit `scripts/deploy.sh` (Smoke-Test). Ein Deployment auf dem echten Proxmox-LXC wurde noch nicht durchgeführt; die ersten Schritte dort sind der eigentliche Praxistest.
