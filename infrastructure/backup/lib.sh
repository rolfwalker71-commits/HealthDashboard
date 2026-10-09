# Gemeinsame Hilfen der Backup-Skripte (POSIX-sh, läuft in postgres:17-alpine und auf macOS/Linux).
BACKUP_DIR="${BACKUP_DIR:-/backups}"
RETENTION_DAYS="${RETENTION_DAYS:-90}"
LOG_FILE="${LOG_FILE:-$BACKUP_DIR/backup.log}"

log() {
  # Protokoll im Schweizer Format dd.MM.yyyy HH:mm; nie Inhalte, nur Dateinamen und Zähler
  line="$(date +'%d.%m.%Y %H:%M') $*"
  echo "$line"
  [ -d "$BACKUP_DIR" ] && echo "$line" >> "$LOG_FILE" || true
}

sha256_of() {
  if command -v sha256sum >/dev/null 2>&1; then sha256sum "$1" | cut -d' ' -f1; else shasum -a 256 "$1" | cut -d' ' -f1; fi
}

verify_dump() {
  # $1 = Dump-Datei. Prüft Prüfsumme (falls vorhanden) und Lesbarkeit des Archivs.
  f="$1"
  [ -f "$f" ] || { log "FEHLER: Datei fehlt: $f"; return 1; }
  if [ -f "$f.sha256" ]; then
    want="$(cut -d' ' -f1 "$f.sha256")"
    have="$(sha256_of "$f")"
    [ "$want" = "$have" ] || { log "FEHLER: Prüfsumme stimmt nicht: $f"; return 1; }
  else
    log "WARNUNG: keine Prüfsumme für $f"
  fi
  pg_restore --list "$f" >/dev/null 2>&1 || { log "FEHLER: Archiv nicht lesbar: $f"; return 1; }
}
