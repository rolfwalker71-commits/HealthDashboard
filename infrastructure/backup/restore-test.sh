#!/bin/sh
# Regelmässiger Restore-Test: stellt die neueste Sicherung in eine Wegwerf-Datenbank wieder her und prüft sie.
# Aufruf: restore-test.sh [dump-datei]   (Standard: neueste in $BACKUP_DIR/dumps)
set -eu
. "$(dirname "$0")/lib.sh"
dump="${1:-$(ls -1t "$BACKUP_DIR"/dumps/health-*.dump 2>/dev/null | head -n 1)}"
[ -n "$dump" ] || { log "RESTORE-TEST FEHLER: keine Sicherung gefunden"; exit 1; }
scratch="health_restore_test"
"$(dirname "$0")/restore-db.sh" "$dump" "$scratch" >/dev/null
q() { psql -At -d "$scratch" -c "$1"; }
fail() { log "RESTORE-TEST FEHLER: $1"; psql -d "${PGADMINDB:-postgres}" -qc "DROP DATABASE IF EXISTS $scratch WITH (FORCE)" || true; exit 1; }

tables="$(q "SELECT count(*) FROM information_schema.tables WHERE table_schema='public'")"
[ "$tables" -ge 1 ] || fail "keine Tabellen in der wiederhergestellten Datenbank"
rev="$(q "SELECT count(*) FROM alembic_version" 2>/dev/null || echo 0)"
[ "$rev" -ge 1 ] || fail "alembic_version leer oder fehlt"
users="$(q "SELECT count(*) FROM users" 2>/dev/null || echo ERR)"
[ "$users" != "ERR" ] || fail "Tabelle users nicht lesbar"
if [ -n "${EXPECT_MIN_USERS:-}" ] && [ "$users" -lt "$EXPECT_MIN_USERS" ]; then fail "weniger Benutzer als erwartet ($users < $EXPECT_MIN_USERS)"; fi
samples="$(q "SELECT count(*) FROM health_samples" 2>/dev/null || echo 0)"

psql -d "${PGADMINDB:-postgres}" -qc "DROP DATABASE IF EXISTS $scratch WITH (FORCE)"
log "RESTORE-TEST OK: $(basename "$dump") – $tables Tabellen, $users Benutzer, $samples Messwerte"
