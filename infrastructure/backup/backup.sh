#!/bin/sh
# Konsistente PostgreSQL-Sicherung (pg_dump im Custom-Format) mit Prüfsumme, Archivprüfung und Aufbewahrung.
# Verbindung über die Standard-Variablen PGHOST, PGPORT, PGUSER, PGPASSWORD, PGDATABASE.
# Aufruf: backup.sh [bezeichnung]   (Standard: daily)
set -eu
. "$(dirname "$0")/lib.sh"
label="${1:-daily}"
umask 077
mkdir -p "$BACKUP_DIR/dumps"
ts="$(date +%Y%m%d-%H%M%S)"
file="$BACKUP_DIR/dumps/health-$ts-$label.dump"

log "Sicherung gestartet ($label)"
if ! pg_dump --format=custom --no-owner --compress=6 --file "$file.partial"; then
  rm -f "$file.partial"; log "FEHLER: pg_dump fehlgeschlagen"; exit 1
fi
mv "$file.partial" "$file"
echo "$(sha256_of "$file")  $(basename "$file")" > "$file.sha256"
verify_dump "$file"
size="$(wc -c < "$file" | tr -d ' ')"
log "Sicherung fertig: $(basename "$file") ($size Bytes)"

# Aufbewahrung: Sicherungen älter als RETENTION_DAYS Tage löschen
old="$(find "$BACKUP_DIR/dumps" -name 'health-*.dump' -mtime "+$RETENTION_DAYS" | wc -l | tr -d ' ')"
find "$BACKUP_DIR/dumps" -name 'health-*.dump' -mtime "+$RETENTION_DAYS" -exec sh -c 'rm -f "$1" "$1.sha256"' _ {} \;
find "$BACKUP_DIR/dumps" -name 'health-*.dump.sha256' -mtime "+$RETENTION_DAYS" -delete
[ "$old" = "0" ] || log "Aufbewahrung: $old alte Sicherung(en) nach $RETENTION_DAYS Tagen gelöscht"
