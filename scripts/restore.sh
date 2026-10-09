#!/usr/bin/env bash
# Stellt die Datenbank aus einer Sicherung wieder her.
# Aufruf: scripts/restore.sh backups/dumps/health-YYYYMMDD-HHMMSS-daily.dump
# ACHTUNG: Ersetzt ALLE aktuellen Daten durch den Stand der Sicherung. Danach werden Benutzerlöschungen
# aus dem Löschprotokoll erneut angewendet, damit gelöschte Konten nicht wieder auftauchen.
set -euo pipefail
cd "$(dirname "$0")/.."
dump="${1:?Pfad zur Sicherung fehlt}"
[ -f "$dump" ] || { echo "FEHLER: Datei nicht gefunden: $dump"; exit 1; }
set -a; . ./.env; set +a
read -r -p "Alle aktuellen Daten werden durch '$dump' ersetzt. Zum Bestätigen RESTORE eingeben: " ok
[ "$ok" = "RESTORE" ] || { echo "Abgebrochen."; exit 1; }
C="docker compose"

echo "==> Sicherung des aktuellen Stands (falls möglich)"
$C up -d db backup
$C exec -T backup sh /scripts/backup.sh before-restore || echo "WARNUNG: Sicherung vor der Wiederherstellung fehlgeschlagen"

echo "==> Anwendung anhalten"
$C stop web api worker

echo "==> Wiederherstellung"
$C exec -T -e PGADMINDB=postgres backup sh /scripts/restore-db.sh "/backups/dumps/$(basename "$dump")" "${POSTGRES_DB}"

echo "==> Datenbankschema auf den aktuellen Stand bringen und Löschungen erneut anwenden"
$C --profile tools run --rm migrate
$C run --rm --no-deps api python -m health_api.cli apply-deletions

echo "==> Anwendung starten"
$C up -d api worker web
echo "Fertig. Prüfe die Anmeldung und den Synchronisationsstatus."
