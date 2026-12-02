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
| 16 | Routenpunkte als Float-Spalten (lat/lon) statt PostGIS-Geometrie; Entfernung, Höhenprofil und Splits werden in Python berechnet | Einfach, auf SQLite testbar; PostGIS bleibt im Image für spätere räumliche Abfragen |
| 17 | Kartenkacheln konfigurierbar (`HEALTH_MAP_TILE_URL`, Standard OpenStreetMap, leer = ohne Kacheln) | Der Kartenanbieter sieht den Kartenausschnitt; für volle Privatsphäre eigenen Tile-Server eintragen |
| 18 | Kumulative Tageswerte (z. B. Schritte): pro Tag eine primäre Quelle (bevorzugt «Watch», sonst grösste Summe) | Verhindert Doppelzählung von iPhone, Watch und Drittanbietern |
| 19 | Schlaf: pro Sitzung zählt eine primäre Quelle (bevorzugt mit Phasen); Sitzungen getrennt durch Lücken > 2 h; Nacht = Tag des Aufwachens | Keine Doppelzählung überlappender Meldungen |
| 20 | Pulszonen nach % der eingestellten maximalen Herzfrequenz (Standard 190) | Geburtsdatum wird nicht übertragen |
| 21 | Nicht unterstützt in V1: Herzschlagserien, Audiogramme, Gemütszustand, Eigenschaften; klinische Daten bleiben lokal | Datenschutz und Aufwand; transparent ausgewiesen |
| 22 | Bundle-ID `ch.rolfwalker.healthsync`, Team `9XZWUZ7Z26` | Muster der übrigen Apps des Betreibers |
| 23 | Row-Level-Security: API verbindet als Rolle `health_app` (ohne BYPASSRLS), Migration 0009 legt je Tabelle mit `user_id` die Richtlinie `user_isolation` an; Worker, Migrationen und Backups nutzen die Besitzerrolle | Zweite Schutzschicht gegen vergessene Filter im Code |
| 24 | Familienfreigaben nur innerhalb der Familie, je Kategorie; GPS-Routen als eigene Kategorie; Administratoren sehen keine Gesundheitsdaten | Datenschutz, Einwilligung pro Person |
| 25 | Kartenanbieter konfigurierbar: Apple Karten (MapKit JS, Server-Token) mit automatischem Rückfall auf MapLibre/OSM | Schlüssel liegt noch nicht vor; App funktioniert ohne |
| 26 | Backup: tägliche lokale Sicherung, 90 Tage, Restore-Selbsttest in CI | Vorgabe; nur lokal, keine externe Kopie |
| 27 | Löschprotokoll liegt ausserhalb der Datenbank und wird nach einem Restore erneut angewendet | Gelöschte Daten dürfen nach Wiederherstellung nicht zurückkehren |
| 28 | KI standardmässig aus; Zustimmung widerrufbar, sensible Daten mit eigener Zustimmung; Werkzeuge fest an den angemeldeten Benutzer gebunden | Datenschutz |
| 29 | Berichte und Benachrichtigungen ohne E-Mail; Web Push mit VAPID, Schlüssel verschlüsselt in `system_settings` | Kein SMTP in V1 (siehe 6) |
| 30 | Alembic-Zweige 0005/0006/0007 parallel entwickelt und mit Merge-Revision 0008 vereint | Parallele Arbeit ohne Konflikte |
| 31 | Tagesform = Mittel der Abweichungen (z-Wert, begrenzt auf ±2) von Ruhepuls, HRV, Schlaf und Schritten gegenüber dem eigenen 28-Tage-Schnitt; Gewichte 30/30/25/15 %, mindestens zwei Werte | Orientierung am eigenen Normalbereich; keine medizinische Aussage, daher immer mit Hinweis |
| 32 | Trainingsbelastung als grobe Schätzung: Minuten × (Ø-Puls/190)² × 2, ohne Puls Faktor 0,65; Verhältnis 7 Tage / Ø 4 Wochen mit Zonen 0,8 / 1,3 / 1,5 | Kein Zugriff auf individuelle Maximalpuls-Werte; transparent als Schätzung ausgewiesen |
| 33 | Zusammenhänge nur bei |r| ≥ 0,4, p ≤ 0,05 und mindestens 20 gemeinsamen Tagen; Hinweis «keine Ursache» immer sichtbar | Zufallstreffer vermeiden, Fehlschlüsse vorbeugen |
| 34 | Notizen/Ereignisse sind nur für die eigene Person sichtbar (keine Freigabe), mit Row-Level-Security | Privatsphäre; Notizen können sensible Hinweise enthalten |
| 35 | Zahlenschrift Dosis wird lokal mitgeliefert (`@fontsource-variable/dosis`), nicht von Google Fonts geladen | CSP bleibt streng, Offline-Betrieb, keine Datenweitergabe |
| 36 | iOS-Widget zeigt nur Status (Zeit, Anzahl, Zustand, Fortschritt), geteilt über die App Group `group.ch.rolfwalker.healthsync` | Keine Gesundheitswerte ausserhalb der App |
| 37 | Oberfläche «Farbfelder»: neutrale Fläche, weisse Karten ohne Rand, kräftige Farbfelder je Bereich mit weisser Schrift (Kontrast ≥ 4.5:1 geprüft), Navigation als Pillen oben, Zahlen und Titel in Big Shoulders Display, Text in Hanken Grotesk (beide lokal gebündelt) | Entwurf C vom 10.10.2026: klare Hierarchie statt gleichförmiger Kacheln. Ersetzt die Schrift aus Nr. 35 (Dosis); die CSP bleibt streng |
| 38 | Details öffnen als Fly-in von rechts (Messwert, Kategorie, Begriff, Coach); die Detailseite bleibt erreichbar («Vollständige Seite») | Liste und Kontext bleiben sichtbar; ein Klick statt Seitenwechsel |
| 39 | Die Gesundheit-Liste zeigt Verläufe sofort (Sammelabruf `GET /data/sparklines`, höchstens 60 Typen je Aufruf). Abweichung = letzter Wert gegenüber dem Schnitt der bis zu 28 Tage davor (mindestens 7 Werte), üblicher Bereich = 25.–75. Perzentil derselben Tage; ein unvollständiger heutiger Tag bei kumulativen Werten (Schritte) hat keine Abweichung | Gleiche Logik wie die Tagesform (Nr. 31); keine Fehlalarme am Morgen |
| 40 | Der Coach ist eine Persona des bestehenden KI-Agenten (kein eigener Dienst, keine Migration); das Kontextfeld enthält nur Kennungen (Messgrösse, Gruppe, Ansicht), der Server übernimmt nur bekannte Kennungen; neue Werkzeuge `get_daily_form`, `get_training_load`, `get_weekly_summary` | Gleiche Zustimmung, gleiche Grenzen und gleiche Nutzungsstatistik wie der Assistent (Nr. 28); Kennungen sind Daten, keine Anweisungen |
| 41 | Erklärungen zu Kategorien, Messwerten und Begriffen sind ein statisches Lexikon in den Übersetzungen (`glossary.*`, de und en) und brauchen keine KI; der Coach ordnet nur die eigenen Werte ein. Ein Test verlangt einen Eintrag für jede anzeigbare Messgrösse des Katalogs | Erklärungen sind sofort da, kosten nichts, gehen an keinen Anbieter und sind redaktionell prüfbar |
| 42 | «Besser/schlechter» wird nur dort farbig markiert, wo die Richtung allgemein anerkannt ist (z. B. Ruhepuls tiefer, HRV und Schritte höher); sonst neutral, immer mit Pfeil und Vorzeichen | Vermeidet Fehldeutungen und verlässt sich nie nur auf Farbe |
| 43 | Der Check-up ist regelbasiert (`health_api/checkup.py`) und liefert Befunde mit Schweregrad, Belegen und Hilfeschlüsseln; der Coach erhält ihn als Werkzeug `get_health_checkup` und formuliert nur. Texte zu Befunden und Hilfen sind feste Übersetzungen, Richtwerte stehen in `docs/INSIGHTS.md` | Die Zahlen und Schwellen bleiben nachvollziehbar und testbar, es gibt keine erfundenen Befunde, und der Check-up funktioniert ohne KI-Anbieter |
| 44 | Der Check-up wird als Mitteilung `checkup` gemeldet: stündlicher Lauf, ab 08:00 Ortszeit, eine gebündelte Mitteilung je Tag, Wartezeit je Befund und Schweregrad (7/21 Tage), Verschärfung sofort; Text aus festen Bausteinen ohne Messwerte | Wenig Störung, keine Doppelmeldung zur Art `trend`, und Push-Texte bleiben frei von Gesundheitswerten |
| 45 | Der KI-Bericht zum Check-up ist Opt-in (`checkup_report`, Standard aus), ersetzt den festen Text nur bei Erfolg und fällt sonst darauf zurück; an den Anbieter gehen nur die neuen Befunde | Spart Kosten, sendet ohne Wunsch nichts an einen Anbieter, und die Mitteilung hängt nie von der KI ab |
| 46 | Erklärgrafiken im Coach sind fest eingebaute SVG-Komponenten, die der Coach nur über Marker `[[viz:<id>]]` aufruft (höchstens zwei je Antwort, nur bekannte Kennungen); Zahlen holt die Oberfläche selbst | Marker sind Daten, kein Weg für Anweisungen oder HTML des Modells, und die Zahlen bleiben nachvollziehbar |
| 47 | Sprachausgabe über die Browser-Stimme (Web Speech API), die Figur animiert nur den Mund während des Sprechens; keine Cloud-Stimme, keine Lippensynchronisation | Kostenlos und lokal, es verlässt kein Text das Gerät; ein weiterer Anbieter wäre eine eigene Zustimmung und Kostenfrage |
| 48 | Cloud-Stimme als Opt-in: ein Google-Schlüssel für die Installation (Administration), Zustimmung je Person, Text nur über den Server, keine Speicherung, Monatslimit (Standard 900’000 Zeichen) mit Rückfall auf die Browser-Stimme | Natürlichere Stimme ohne Pflicht; Schlüssel nie im Browser, Kosten begrenzt und im Gratis-Kontingent von Chirp 3 HD, und ohne Cloud bleibt alles lokal |
| 49 | Android: HealthKit-Kennungen bleiben die internen Typnamen, die App rechnet Health Connect darauf um; HRV (RMSSD) ist ein eigener Typ und wird nie mit SDNN vermischt | Kein Umbau von Daten, API, Web und KI; Werte bleiben vergleichbar nur dort, wo sie es sind |
| 50 | Herkunft (`apple_health`/`health_connect`) bestimmt der Server aus der Geräteplattform; angezeigt werden alle Plattformen, die Daten geliefert haben, auch wenn bei Summen nur eine Quelle je Tag zählt | Nutzerwunsch: bei Daten von beiden beide Zeichen |
| 51 | Trainings von beiden Plattformen mit mindestens halber Zeitüberschneidung zählen beim Lesen einmal; gespeichert bleiben beide | Keine Doppelzählung, nichts geht verloren |
| 52 | Logos: Health Connect offiziell, Apple neutrales Symbol mit Namen | Apples Regeln für ihr Symbol in Web-Apps sind nicht geklärt |
| 53 | Android-Verteilung als signierte APK im privaten GitHub-Release (Tag `android-…`, nicht `v…`) | Kein Play-Konto nötig; `v*`-Tags bauen die Server-Images |
| 54 | Schalter «Beide / iOS / Android» filtert serverseitig und zentral (ORM-Kriterium je Anfrage); Coach, Berichte und Mitteilungen nutzen weiterhin alle Daten | Kennzahlen müssen zur Auswahl passen, nicht nur die Anzeige; Hintergrundläufe kennen keine Auswahl |
| 55 | Repository seit 02.12.2026 öffentlich (Entscheid des Betreibers), Historie vorher auf Geheimnisse geprüft | Download der APK ohne Anmeldung |
