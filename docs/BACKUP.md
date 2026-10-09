# Sicherung und Wiederherstellung

## Was gesichert wird

Alle nicht reproduzierbaren Daten liegen in **PostgreSQL** (Benutzer, Gesundheitsdaten, Dashboards, Berichte, KI-Konversationen, Ziele, Freigaben, Push-Schlüssel, verschlüsselte KI-Zugangsdaten). Redis enthält nur Warteschlangen und Zähler und ist reproduzierbar. Die Konfiguration (`.env`) liegt nicht in der Datenbank: **Sichere sie separat** (Passwortmanager). Ohne `HEALTH_SECRET_KEY` sind verschlüsselte Werte (KI-API-Schlüssel, VAPID-Schlüssel) nach einer Wiederherstellung nicht lesbar.

## Täglich, lokal, 90 Tage

Der Dienst `backup` in `docker-compose.yml` erstellt täglich um 02:30 (Zeitzone Europe/Zurich, `BACKUP_TIME`) eine Sicherung mit `pg_dump` (Custom-Format) nach `backups/dumps/health-<Datum>-<Zeit>-daily.dump` (+ `.sha256`), prüft das Archiv und löscht Sicherungen, die älter als 90 Tage sind (`BACKUP_RETENTION_DAYS`). Jeden Sonntag folgt ein **Restore-Test**: die neueste Sicherung wird in eine Wegwerf-Datenbank wiederhergestellt und geprüft (Tabellen, Schemaversion, Benutzer). Das Protokoll steht in `backups/backup.log` (Format `dd.MM.yyyy HH:mm`, ohne Inhalte). Vor jedem Deployment (`scripts/deploy.sh`) entsteht zusätzlich eine Sicherung `pre-deploy`.

Sofort sichern: `scripts/backup-now.sh [bezeichnung]`.

> **Grenze:** Die Sicherungen liegen auf demselben Host wie die Datenbank (bewusst kein Offsite-Backup). Sie schützen vor Fehlbedienung und Datenfehlern, **nicht** vor dem Ausfall oder Verlust des ganzen Servers. Das Verzeichnis `backups/dumps` ist auf Modus 700 gesetzt, weil es alle Gesundheitsdaten enthält.

## Wiederherstellen

```bash
scripts/restore.sh backups/dumps/health-20261009-023000-daily.dump
```

Das Skript fragt zur Bestätigung (`RESTORE`), sichert den aktuellen Stand (`before-restore`), hält die Anwendung an, stellt die Datenbank wieder her, bringt das Schema mit den Migrationen auf den aktuellen Stand und wendet das Löschprotokoll erneut an.

## Löschungen und Backups

Löscht eine Person ihr Konto (oder die Administration), wird die Benutzer-ID mit Zeitpunkt in `backups/ledger/deletions.log` protokolliert (keine Gesundheitsdaten, keine E-Mail). Das Protokoll liegt **ausserhalb der Datenbank**. Nach jeder Wiederherstellung löscht `python -m health_api.cli apply-deletions` die darin aufgeführten Konten erneut, sodass gelöschte Personen nicht aus einer älteren Sicherung zurückkehren. Ältere Sicherungsdateien, die das gelöschte Konto noch enthalten, werden durch die 90-Tage-Aufbewahrung automatisch entfernt. Sichere `backups/ledger` mit.

## Tests

- `infrastructure/backup/selftest.sh` (CI-Job `test-backup`, läuft in `postgres:17-alpine`): Sicherung, Prüfsumme, Dateimodus 600, **inhaltlich identische** Wiederherstellung (inkl. Unicode), Restore-Test, Ablehnung beschädigter Archive, Aufbewahrung (alt gelöscht, neu behalten), Protokollformat.
- CI-Job `smoke-deploy`: Sicherung und Restore-Test innerhalb des echten Compose-Stacks.
- Ein echter Wiederherstellungsversuch auf dem Proxmox-LXC mit deinen Daten ist **noch nicht** gemacht worden. Führe nach dem ersten Betrieb einmal `scripts/restore.sh` auf einer Testkopie durch.
