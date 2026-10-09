# Implementierungsplan

Reihenfolge laut Masterprompt; jede Phase endet mit Tests und einem Eintrag in `PROGRESS.md`.

1. **Fundament:** Repo, Compose, CI/GHCR, PostgreSQL, FastAPI, Benutzer/Einladungen, Auth, Migrationen.
2. **HealthKit:** iOS-App, Datenkatalog (versioniert), Berechtigungen pro Typ, historischer Import, inkrementelle Sync
   (Anchored/Observer), Geräte, Deduplizierung, `health_samples`, `sync_*`-Tabellen.
3. **Dashboards:** React-Web (Vite, Tailwind), iOS-Dashboard, Widgets, Aggregation, Analysen, Filter.
4. **Spezialfunktionen:** Workouts, GPS-Routen (MapKit/MapLibre/PostGIS), Höhenprofile, Schlafanalyse.
5. **KI und Reporting:** Provider-Gateway (OpenAI/Anthropic/Ollama), Tool Calling, Berichte (PDF/CSV/JSON),
   Benachrichtigungen, Ziele.
6. **Produktionsreife:** Row-Level Security, Sicherheits-Review, Performance, Backup/Restore, Dokumentation.

Offene Punkte (kein Blocker): Push-Benachrichtigungen benötigen Apple-Developer-Programm und APNs-Schlüssel.
