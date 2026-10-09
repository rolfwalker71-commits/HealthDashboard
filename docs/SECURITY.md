# Sicherheit und Datenschutz

Gesundheitsdaten sind besonders schützenswert. Diese Übersicht beschreibt, was umgesetzt ist und wo die Grenzen liegen.

## Anmeldung und Sitzungen

- Registrierung nur per Einladung der Administration; keine Selbstregistrierung.
- Passwörter mit **Argon2id**, mindestens 12 Zeichen. Gleiche Fehlermeldung und angeglichene Antwortzeit bei unbekanntem Konto.
- Kurzlebiges Access-Token (15 Minuten, enthält eine Sitzungskette) und **rotierendes Refresh-Token**. Wird ein bereits benutztes Refresh-Token erneut vorgelegt, wird die ganze Kette widerrufen (Diebstahlerkennung).
- Abmeldung, Gerätewiderruf, Passwortwechsel, Passwort-Zurücksetzen und Deaktivierung beenden Sitzungen sofort (das Access-Token wird bei jedem Aufruf gegen die aktive Sitzung geprüft).
- Rate-Limiting der Anmeldung je IP und je E-Mail (Redis); begrenzte Exporte.
- **Web:** Das Refresh-Token liegt nur als `HttpOnly`-, `Secure`-, `SameSite=Strict`-Cookie (Pfad `/api/v1/auth/web`), das Access-Token nur im Arbeitsspeicher; **nichts im localStorage**. Schreibende Cookie-Endpunkte verlangen den Header `X-Requested-With` (CSRF-Schutz).
- **iOS:** Tokens im Keychain; HTTPS-Pflicht.
- Zwei-Faktor-Authentifizierung ist nicht Teil von Version 1.

## Mandantentrennung (mehrschichtig)

1. **Serverseitige Prüfung:** Jeder Datenzugriff ist an den angemeldeten Benutzer gebunden. Freigaben von Familienmitgliedern werden bei jedem Aufruf geprüft (Freigabe vorhanden, nicht widerrufen, gleiche Familie, Kategorie erlaubt).
2. **PostgreSQL Row-Level Security:** Die API verbindet sich mit der Rolle `health_app` (kein Superuser, `NOBYPASSRLS`). Jede Transaktion wird mit `app.user_id` an den Datenbesitzer gebunden; Richtlinien auf allen Tabellen mit `user_id` erlauben nur passende Zeilen. Auch eine vergessene `WHERE`-Klausel liefert so keine fremden Daten (getestet gegen echtes PostgreSQL). Worker, Migrationen und Backups nutzen die Besitzerrolle.
3. **Tests:** Mandantentrennung ist für Synchronisation, Daten, Workouts, Routen, Schlaf, Analysen, Exporte, KI-Werkzeuge, Berichte und Freigaben automatisiert getestet.

Administratoren verwalten Konten, haben aber **keinen** Zugriff auf Gesundheitsdaten oder Chatinhalte anderer.

## Freigaben

Standardmässig ist alles privat. Freigaben sind explizit, je Kategorie, nur innerhalb der Familie und jederzeit widerrufbar. **GPS-Routen** sind eine eigene Kategorie und nie in «Workouts» enthalten. Klinische Daten werden nie übertragen.

## KI

Standardmässig aus. Zustimmung vor erster Nutzung, widerrufbar; sensible Kategorien nur mit separater Zustimmung. Keine freien SQL-Abfragen: nur freigegebene Werkzeuge, die serverseitig an den Benutzer gebunden sind. API-Schlüssel verschlüsselt (Fernet). Keine Diagnosen, keine Notfallüberwachung. Details: `docs/AI.md`.

## Transport und Härtung

HTTPS (Nginx Proxy Manager). Der Web-Container setzt `Content-Security-Policy`, `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`. Container laufen unprivilegiert mit `no-new-privileges`; Datenbank und Redis sind nicht öffentlich erreichbar. Docker-Images und Abhängigkeiten werden in CI auf Schwachstellen geprüft (pip-audit, npm audit, Trivy); bei kritischen Funden wird nicht veröffentlicht.

## Daten und Löschung

- **Export:** `GET /api/v1/me/export` liefert alle eigenen Daten als ZIP (ohne Geheimnisse). Neue Tabellen werden automatisch einbezogen (Test verhindert vergessene Tabellen).
- **Löschung:** `DELETE /api/v1/me` (mit Passwort) löscht das Konto samt aller Daten vollständig. Löschungen werden nach Wiederherstellungen erneut angewendet (siehe `docs/BACKUP.md`).
- **Logs:** Keine Gesundheitswerte, Prompts oder Tokens in technischen Logs. Das Audit-Log enthält nur Metadaten (Aktion, Zeitpunkt, IP).
- **PWA-Cache:** Der Service Worker speichert nur statische Dateien, nie API-Antworten. Der Offline-Speicher ist ein Opt-in und wird bei der Abmeldung gelöscht.

## Bekannte Grenzen

- Sicherungen liegen nur lokal (bewusste Entscheidung) und schützen nicht vor Totalverlust des Servers.
- iOS-Hintergrundsynchronisation ist von iOS abhängig und nicht garantiert.
- Kartenanbieter (Apple oder OpenStreetMap) sehen den Kartenausschnitt (siehe `docs/MAPS.md`); externe KI-Anbieter sehen die für eine Frage nötigen, aggregierten Daten.
- Kindtabellen ohne eigene `user_id` (z. B. Routenpunkte) sind nicht selbst durch RLS geschützt, sondern nur über ihre geschützte Elterntabelle erreichbar.
- Ein unabhängiges Sicherheits-Audit oder Penetrationstest hat **nicht** stattgefunden.
