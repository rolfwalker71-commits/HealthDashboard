# Berichte, Benachrichtigungen, Ziele und Web Push

## Berichte

- Erstellen: `POST /api/v1/reports` (Zeitraum wöchentlich, monatlich oder eigener Zeitraum bis 400 Tage). Abruf als PDF, CSV oder JSON
  (`/reports/{id}/pdf|csv|json`), Liste, Löschen. Code: `health_api/reporting/`.
- Berichte enthalten nur die eigenen Daten der angemeldeten Person; es gibt keine Berichte über Familienmitglieder.
- Zeitpläne (`GET/PUT /reports/schedules`): wöchentlich oder monatlich automatisch, optional mit KI-Zusammenfassung (nur mit gültiger
  KI-Zustimmung, siehe `AI.md`). Der Worker prüft stündlich (`scheduled_reports`). Es werden **keine E-Mails** versendet; der fertige
  Bericht erscheint in der App, dazu eine Benachrichtigung.

## Benachrichtigungen

- Arten: `sync_problem`, `import_error`, `report_ready`, `goal_progress`, `goal_achieved`, `trend`, `admin_message`. Je Art lassen sich
  «Mitteilung» und «Push» einzeln ausschalten (`/notifications/settings`).
- Glocke in der Oberfläche mit Zähler (`/notifications/unread-count`), Lesen, Alle lesen, Löschen. Die Administration kann eine
  Mitteilung an alle senden (`POST /admin/notifications`).
- Worker-Aufgaben: Synchronisationsprüfung (keine Daten seit 48 h), Trendprüfung, Zielauswertung (alle 15 Minuten), Bereinigung alter
  Mitteilungen (täglich 03:30). Doppelte Meldungen verhindert die Tabelle `notification_events`.

## Ziele

`/api/v1/goals` (Anlegen, Ändern, Löschen) und `/goals/progress` (Fortschritt je Zeitraum). Das Dashboard hat ein Ziel-Widget.

## Web Push

- Standard VAPID. Das Schlüsselpaar wird beim ersten Bedarf erzeugt und in `system_settings` gespeichert; der private Schlüssel ist mit
  Fernet verschlüsselt (Schlüssel per HKDF aus `HEALTH_SECRET_KEY`). Wird dieser Schlüssel geändert, muss das Paar neu erzeugt
  werden und alle Geräte müssen sich neu anmelden.
- Endpunkte: `GET /push/vapid-public-key`, `POST|DELETE /push/subscribe`, `POST /push/test`. Der Service Worker (`apps/web/src/sw.ts`,
  `injectManifest`) zeigt Mitteilungen an und öffnet die passende Seite.
- Abonnements (`endpoint`, `p256dh`, `auth`) sind Geheimnisse: Sie stehen **nicht** im Datenexport.
- Auf iOS funktioniert Web Push nur für die zum Home-Bildschirm hinzugefügte PWA (ab iOS 16.4). **Nicht auf einem echten iPhone getestet.**
- Push-Texte enthalten keine Gesundheitswerte, nur allgemeine Hinweise.
