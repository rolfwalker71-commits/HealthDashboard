#!/bin/sh
# Stellt eine Sicherung in eine (neu angelegte) Datenbank wieder her.
# Aufruf: restore-db.sh <dump-datei> <ziel-datenbank>
# ACHTUNG: Eine bestehende Zieldatenbank mit diesem Namen wird gelöscht.
set -eu
. "$(dirname "$0")/lib.sh"
dump="${1:?Dump-Datei fehlt}"; target="${2:?Zieldatenbank fehlt}"
verify_dump "$dump"
admin_db="${PGADMINDB:-postgres}"
log "Wiederherstellung nach '$target' aus $(basename "$dump")"
psql -v ON_ERROR_STOP=1 -d "$admin_db" -qc "DROP DATABASE IF EXISTS \"$target\" WITH (FORCE)"
psql -v ON_ERROR_STOP=1 -d "$admin_db" -qc "CREATE DATABASE \"$target\""
# PostGIS (und weitere Erweiterungen) gehören zum Dump; --exit-on-error bricht bei Problemen ab
pg_restore --no-owner --exit-on-error --dbname "$target" "$dump"
log "Wiederherstellung abgeschlossen: $target"
