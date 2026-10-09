# Phase 5: Notizen der Agenten (Stand 09.10.2026 20:40)

Beide Teile sind laut Agenten gebaut und lokal getestet (zuletzt gemeinsam: Backend 209 bestanden, 5 übersprungen; Vitest 68; Playwright 70; `tsc` und Ruff sauber). Nicht geprüft: echte KI-Anbieter, echter Push-Dienst (FCM/APNs), Push auf echtem iPhone.

## Beim Zusammenführen beachten
- **Alembic:** `0005_ai`, `0006_reports_notifications`, `0007_sharing` haben alle `down_revision="0004"` → Merge-Revision `0008`, danach RLS-Migration `0009` (siehe `HANDOVER.md`). Zusätzliche Tabelle `notification_events` (Berichte-Teil) und Spalte `ai_providers.api_key_last4` (KI-Teil) in `rls_tables()`/Export/Löschtest prüfen.
- **RLS:** Die Admin-Nutzungsabfrage der KI (`/admin/ai/usage`) liest über alle Benutzer; mit der eingeschränkten Rolle `health_app` und aktivem RLS liefert sie ohne Richtlinie/Besitzerrolle nichts. Lösung nötig (siehe `docs/AI.md`). Dasselbe gilt für den Worker (`notify/jobs.py` liest alle aktiven Benutzer): Worker muss mit der Besitzerrolle laufen (so in `docker-compose.yml` vorgesehen).
- **Berichte → KI:** `generate_report_comment(db, user, data, lang)` macht intern `db.commit()` auf der übergebenen Sitzung. Ob der Berichte-Teil sie korrekt aufruft, wurde nicht gegen den echten KI-Zweig geprüft (nur mit Fake-Modul).
- **Push:** `HEALTH_VAPID_SUBJECT` (Standard `mailto:admin@example.com`) auf eine echte Adresse setzen, Apple lehnt ungültige Absender ab. In `.env.example` und `docker-compose.yml` ergänzen.
- **Service Worker:** `vite.config.ts` nutzt jetzt `injectManifest` mit `src/sw.ts`; die E2E-Prüfung «PWA: … API wird nie gecacht» lief unverändert grün.
- **Tests parallel:** Standard-SQLite `./test.db` kollidiert bei parallelen Läufen; `TEST_DATABASE_URL` mit eigener Datei verwenden. Playwright-Läufe nicht parallel starten (gemeinsames `dist/`).
- **Zeitpläne** für automatische Berichte sind standardmässig aus (Opt-in).
