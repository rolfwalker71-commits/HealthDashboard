#!/bin/sh
# Läuft dauerhaft im Container `backup`: täglich 02:30 Sicherung, sonntags danach ein Restore-Test.
# Zeitpunkt über BACKUP_TIME (HHMM, Standard 0230) in der Zeitzone des Containers (TZ).
set -u
. "$(dirname "$0")/lib.sh"
at="${BACKUP_TIME:-0230}"
mkdir -p "$BACKUP_DIR/dumps" "$BACKUP_DIR/ledger" 2>/dev/null || true
log "Backup-Dienst gestartet (täglich $at, Aufbewahrung $RETENTION_DAYS Tage)"
last=""
while true; do
  today="$(date +%Y%m%d)"
  if [ "$(date +%H%M)" = "$at" ] && [ "$last" != "$today" ]; then
    last="$today"
    sh "$(dirname "$0")/backup.sh" daily || log "FEHLER: tägliche Sicherung fehlgeschlagen"
    if [ "$(date +%u)" = "7" ]; then sh "$(dirname "$0")/restore-test.sh" || true; fi
  fi
  sleep 30
done
