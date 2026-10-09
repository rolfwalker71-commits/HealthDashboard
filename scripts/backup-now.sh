#!/usr/bin/env bash
# Sofortige Sicherung auf dem Proxmox-LXC. Aufruf: scripts/backup-now.sh [bezeichnung]
set -euo pipefail
cd "$(dirname "$0")/.."
docker compose up -d backup
docker compose exec -T backup sh /scripts/backup.sh "${1:-manual}"
ls -lh backups/dumps | tail -n 5
