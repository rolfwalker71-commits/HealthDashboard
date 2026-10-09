# Implementierungsplan

Gilt nach dem Architektur-Nachtrag (09.10.2026): **Native iOS-App = HealthKit. Web-PWA = alles andere.**
Jede Phase endet mit Tests und einem Eintrag in `PROGRESS.md`.

1. **Infrastruktur:** Repo, Compose, CI/GHCR, PostgreSQL, FastAPI, Benutzer/Einladungen, Auth, Migrationen.
2. **Health Sync App (iOS, schlank):** Anmeldung (Keychain, Server-URL), HealthKit-Berechtigungen pro Typ,
   versionierter Datenkatalog, historischer Import (paketweise, fortsetzbar), Observer/Anchored Queries,
   Background Delivery, lokale Warteschlange, Löschungen, Synchronisationsmonitor, Geräteverwaltung,
   Einstellungen, «Health Analytics öffnen». Backend: `health_samples`, `sync_*`, Dedup, Ingest-API.
3. **Web-PWA:** React/Vite/Tailwind, Manifest, Service Worker (nur statische Ressourcen), mobile Navigation
   (7 Bereiche), Dashboard mit Widgets, Gesundheitsdaten, Dark/Light, Offline-Hinweis, Update-Erkennung.
4. **Erweiterte Analysen:** Zeitreihen, Statistiken, Schlaf, Workouts, GPS-Routen (MapLibre/PostGIS),
   Höhenprofile, Pulszonen, Vergleiche, Korrelationen.
5. **KI und Reporting:** KI-Gateway (OpenAI/Anthropic/Ollama), Chat mit Tool Calling, Trendanalysen,
   Berichte (PDF/CSV/JSON), Benachrichtigungen (Web Push), Ziele, Familienfreigaben.
6. **Produktionsreife:** Row-Level Security, Sicherheits-Review, Performance, Backup/Restore, Dokumentation.

Nicht in die iOS-App gehören: Dashboards, Analysen, Schlaf/Gewicht/Workout-Auswertung, Karten, KI,
Berichtsdarstellung, Familienfreigaben, Benutzeradministration.

Stand 09.10.2026: Phasen 1–5 umgesetzt; Phase 6 läuft (RLS-Migration, Dokumentation, CI-Smoke-Test), Tag `v1.0.0` nach grüner CI.

Offene Punkte (kein Blocker): Web Push auf iOS erfordert Installation auf dem Home-Bildschirm und HTTPS.
