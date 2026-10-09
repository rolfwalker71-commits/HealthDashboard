# Entscheidungen

| # | Entscheidung | Begründung |
|---|---|---|
| 1 | Monorepo; iOS-Projekt nach `apps/ios/` verschoben | Struktur gemäss Masterprompt |
| 2 | Docker nur auf Proxmox, Pull aus GHCR; kein lokales Docker | Vorgabe des Betreibers |
| 3 | Backend-Tests in GitHub Actions, optional lokal mit Python ≥ 3.13 | Lokal ist nur Python 3.9 vorhanden |
| 4 | Tests gegen SQLite *und* PostgreSQL; Schema stets über Alembic | Schnelle Tests plus Realitätsnähe; Test vergleicht Migration mit Modell |
| 5 | Access-Token HS256 (15 min) + opake rotierende Refresh-Tokens im DB-Hash | Einfach, widerrufbar, kein Schlüsselpaar-Management |
| 6 | Passwort-Reset durch Administrator (Einmal-Token), kein SMTP in V1 | Keine E-Mail-Zustellung in V1 vorgesehen |
| 7 | Mindestpasswortlänge 12 Zeichen | Aktuelle Empfehlung, keine Zusammensetzungsregeln |
| 8 | Zeitstempel `timestamptz` (UTC); Anzeige `dd.MM.yyyy HH:mm` im Client | Vorgabe |
| 9 | Image-Tags: `latest`, SemVer, `sha-<commit>`; Trivy (CRITICAL) vor Veröffentlichung | Vorgabe 16.5/16.6 |
| 10 | Paketversionen als Untergrenzen in `pyproject.toml`; tatsächliche Versionen stehen im CI-Log | Kein lokaler Lauf möglich; Lockfile folgt, sobald Python 3.13 lokal verfügbar ist |
| 11 | Web-Image in Phase 1 nur statische Seite | React-App folgt in Phase 3 |
| 12 | Architektur-Nachtrag 09.10.2026: schlanke native «Health Sync App», Analysen vollständig in der Web-PWA | Weniger Wartung; ein UI-Code für alle Geräte. Funktionsumfang V1 bleibt, nur die Zuordnung ändert sich |
| 13 | PWA cached nur statische Ressourcen, keine API-/Gesundheitsdaten im Browser-Cache; Token nicht in `localStorage` | Datenschutz; Abmeldung löscht lokale Daten |
| 14 | Web Push in der PWA; iOS-Push nur bei Home-Bildschirm-Installation und Freigabe; App zeigt lokale Hinweise bei Sync-Problemen | Plattformvorgaben von Apple |
| 15 | Es existierte noch keine native Analyse-Oberfläche (nur leeres Xcode-Gerüst), daher keine Verlagerung nötig | Geprüft am 09.10.2026 |
