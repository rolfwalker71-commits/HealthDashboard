# Deployment (Proxmox-LXC, Debian 13)

## Einmalig

1. LXC mit aktivierten Features `nesting=1` (und bei Bedarf `keyctl=1`), Docker Engine + Compose Plugin installieren.
2. Repo klonen (oder nur `docker-compose.yml`, `scripts/`, `.env`): `git clone https://github.com/rolfwalker71-commits/HealthDashboard`.
3. `cp .env.example .env`, Geheimnisse erzeugen (`openssl rand -base64 32` / `-base64 48`), Admin-Zugang setzen.
4. Ist das GHCR-Paket privat: `docker login ghcr.io` mit einem Token mit `read:packages`.
5. Nginx Proxy Manager: Host auf `http://<LXC-IP>:8080`, HTTPS-Zertifikat, «Websockets» an.
   HTTPS mit gültigem Zertifikat ist Pflicht: Die PWA-Installation, der Service Worker und Web Push auf iOS funktionieren nur darüber.

## Update

```bash
git pull
scripts/deploy.sh            # oder: scripts/deploy.sh v1.0.0
```

`deploy.sh` prüft die Konfiguration, zieht Images, startet DB/Redis, sichert (sobald Backup vorhanden),
führt Migrationen aus, startet Container neu und wertet den Healthcheck aus. Es wird nichts gebaut.

## Rollback

Ein Image-Rollback ist nur sicher, wenn die zuletzt angewendete Migration abwärtskompatibel war.
Vorgehen bei Fehler: Logs prüfen (`docker compose logs --tail=100 api`); bei reinem Code-Fehler ohne
Schemaänderung mit `scripts/deploy.sh <vorheriger-tag>` zurückgehen; bei Schemaänderung zuerst die
Sicherung vor dem Deployment einspielen (Restore folgt in Phase 6), danach den vorherigen Tag deployen.
Produktiv empfiehlt sich, `IMAGE_TAG` auf `sha-<commit>` zu setzen statt `latest`.

## Erster Start

Beim ersten Start legt die API den Administrator aus `HEALTH_BOOTSTRAP_ADMIN_*` an (nur wenn keine Benutzer
existieren). Danach die beiden Variablen aus `.env` entfernen. Weitere Personen werden per Einladung angelegt.
