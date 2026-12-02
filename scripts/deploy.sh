#!/usr/bin/env bash
# Deployment auf dem Proxmox-LXC. Zieht fertige Images aus GHCR; baut nichts.
# Aufruf: scripts/deploy.sh [IMAGE_TAG]    (Standard: Wert aus .env bzw. latest)
set -euo pipefail
cd "$(dirname "$0")/.."

[ -f .env ] || { echo "FEHLER: .env fehlt (Vorlage: .env.example)"; exit 1; }
if [ "${1:-}" ]; then export IMAGE_TAG="$1"; fi
# WEB_PORT aus .env lesen (compose liest die Datei selbst, dieses Skript nicht)
if [ -z "${WEB_PORT:-}" ]; then
  WEB_PORT="$(sed -n 's/^WEB_PORT=//p' .env | tail -1 | tr -d '"' | tr -d "'")"
fi
C="docker compose"
STATE=.deploy-state
mkdir -p "$STATE"

echo "==> Verzeichnisse für Sicherungen vorbereiten"
mkdir -p backups/dumps backups/ledger
chmod 700 backups/dumps
chown 10001:10001 backups/ledger 2>/dev/null || chmod 777 backups/ledger  # API-Benutzer (uid 10001) schreibt das Löschprotokoll

echo "==> Konfiguration prüfen"
$C config --quiet
if grep -qE '^\s+build:' docker-compose.yml; then echo "FEHLER: build: in docker-compose.yml"; exit 1; fi

echo "==> Vorherigen Stand merken"
$C images --format json 2>/dev/null > "$STATE/previous-images.json" || true
echo "${IMAGE_TAG:-latest}" > "$STATE/target-tag"

echo "==> Images aus GHCR laden (linux/amd64)"
$C pull api worker web db redis

echo "==> Datenbank starten"
$C up -d db redis
for i in $(seq 1 30); do
  [ "$($C ps --format '{{.Health}}' db)" = "healthy" ] && break
  sleep 2
  [ "$i" = 30 ] && { echo "FEHLER: Datenbank wird nicht healthy"; exit 1; }
done

if [ -z "${SKIP_BACKUP:-}" ]; then
  echo "==> Sicherung vor der Migration"
  $C up -d backup
  $C exec -T backup sh /scripts/backup.sh pre-deploy
fi

echo "==> Migrationen ausführen"
$C --profile tools run --rm migrate

echo "==> Container aktualisieren"
$C up -d --remove-orphans api worker web

echo "==> Healthchecks abwarten"
for i in $(seq 1 40); do
  if curl -fsS "http://127.0.0.1:${WEB_PORT:-8080}/api/health" >/dev/null 2>&1; then OK=1; break; fi
  sleep 3
done
$C ps
if [ -z "${OK:-}" ]; then
  echo "FEHLER: API nicht erreichbar oder nicht bereit. Logs: docker compose logs --tail=100 api"
  curl -sS "http://127.0.0.1:${WEB_PORT:-8080}/api/health" || true; echo  # nennt z. B. eine fehlende Migration
  echo "Rollback: siehe docs/DEPLOYMENT.md (Image-Rollback nur, wenn die Migration abwärtskompatibel ist)."
  exit 1
fi
echo "==> Deployment erfolgreich: $(curl -fsS "http://127.0.0.1:${WEB_PORT:-8080}/api/health")"
