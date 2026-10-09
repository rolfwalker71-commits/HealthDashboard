#!/bin/sh
# Selbsttest der Backup-Skripte gegen eine laufende PostgreSQL-Instanz (CI und lokal).
# Benötigt PGHOST/PGPORT/PGUSER/PGPASSWORD und Rechte zum Anlegen von Datenbanken.
set -eu
here="$(cd "$(dirname "$0")" && pwd)"
export BACKUP_DIR="$(mktemp -d)"
export PGADMINDB="${PGADMINDB:-postgres}"
export LOG_FILE="$BACKUP_DIR/backup.log"
fail() { echo "SELBSTTEST FEHLER: $*"; exit 1; }
psql -d "$PGADMINDB" -qc "DROP DATABASE IF EXISTS health_src WITH (FORCE)"
psql -d "$PGADMINDB" -qc "CREATE DATABASE health_src"
export PGDATABASE=health_src
psql -v ON_ERROR_STOP=1 -q <<'SQL'
CREATE TABLE alembic_version (version_num varchar(32) PRIMARY KEY);
INSERT INTO alembic_version VALUES ('0009');
CREATE TABLE users (id serial PRIMARY KEY, email text NOT NULL, data jsonb, created timestamptz DEFAULT now());
CREATE TABLE health_samples (id serial PRIMARY KEY, user_id int REFERENCES users(id) ON DELETE CASCADE, value double precision, note text);
INSERT INTO users (email, data) SELECT 'u' || g || '@example.com', jsonb_build_object('n', g, 'umlaut', 'äöü’') FROM generate_series(1, 20) g;
INSERT INTO health_samples (user_id, value, note) SELECT (g % 20) + 1, g * 1.5, 'Schlaf – ß-frei' FROM generate_series(1, 5000) g;
SQL
src_sum="$(psql -At -c "SELECT md5(string_agg(t::text, '' ORDER BY id)) FROM health_samples t")"

# 1) Sicherung erzeugen
sh "$here/backup.sh" selftest
dump="$(ls -1 "$BACKUP_DIR"/dumps/health-*-selftest.dump)"
[ -f "$dump.sha256" ] || fail "Prüfsumme fehlt"
[ "$(stat -c %a "$dump" 2>/dev/null || stat -f %Lp "$dump")" = "600" ] || fail "Dump nicht mit Modus 600 angelegt"

# 2) Wiederherstellung ist inhaltlich identisch (auch nach Datenänderung in der Quelle)
psql -qc "DELETE FROM health_samples WHERE id <= 100"
sh "$here/restore-db.sh" "$dump" health_dst
dst_sum="$(PGDATABASE=health_dst psql -At -c "SELECT md5(string_agg(t::text, '' ORDER BY id)) FROM health_samples t")"
[ "$src_sum" = "$dst_sum" ] || fail "wiederhergestellte Daten weichen ab"
[ "$(PGDATABASE=health_dst psql -At -c "SELECT data->>'umlaut' FROM users WHERE id=1")" = "äöü’" ] || fail "Umlaute/Unicode nicht erhalten"

# 3) Restore-Test
EXPECT_MIN_USERS=20 sh "$here/restore-test.sh" "$dump"

# 4) Beschädigtes Archiv wird abgelehnt
cp "$dump" "$BACKUP_DIR/kaputt.dump"; cp "$dump.sha256" "$BACKUP_DIR/kaputt.dump.sha256"
printf 'X' | dd of="$BACKUP_DIR/kaputt.dump" bs=1 seek=200 conv=notrunc 2>/dev/null
if sh "$here/restore-db.sh" "$BACKUP_DIR/kaputt.dump" health_bad >/dev/null 2>&1; then fail "beschädigte Sicherung wurde nicht abgelehnt"; fi

# 5) Aufbewahrung: alte Sicherungen verschwinden, neue bleiben
old="$BACKUP_DIR/dumps/health-20200101-000000-daily.dump"
cp "$dump" "$old"; echo "x  x" > "$old.sha256"; touch -t 202001010000 "$old" "$old.sha256"
mid="$BACKUP_DIR/dumps/health-20990101-000000-daily.dump"
cp "$dump" "$mid"; touch "$mid"
RETENTION_DAYS=90 sh "$here/backup.sh" selftest2
[ ! -e "$old" ] && [ ! -e "$old.sha256" ] || fail "alte Sicherung wurde nicht gelöscht"
[ -e "$mid" ] || fail "neue Sicherung wurde fälschlich gelöscht"
grep -q "alte Sicherung(en) nach 90 Tagen gelöscht" "$LOG_FILE" || fail "Aufbewahrung nicht protokolliert"
grep -qE '^[0-9]{2}\.[0-9]{2}\.[0-9]{4} [0-9]{2}:[0-9]{2} ' "$LOG_FILE" || fail "Protokoll nicht im Format dd.MM.yyyy HH:mm"

psql -d "$PGADMINDB" -qc "DROP DATABASE IF EXISTS health_src WITH (FORCE)" -qc "DROP DATABASE IF EXISTS health_dst WITH (FORCE)"
rm -rf "$BACKUP_DIR"
echo "SELBSTTEST OK"
