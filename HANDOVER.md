# Übergabe: Health Analytics Platform

Stand: 09.10.2026 20:20. Repository: https://github.com/rolfwalker71-commits/HealthDashboard (Branch `main`).

## Ziel

Selbst gehostete Health-Analytics-Plattform für mehrere Familienmitglieder (Masterprompt plus Nachtrag):
**Native iOS-App = HealthKit (schlank). Web-PWA = alles andere.** Backend FastAPI + PostgreSQL/PostGIS + Redis + Worker, Docker-Images nur über GitHub Actions (`linux/amd64`) nach GHCR, Betrieb auf Proxmox-LXC, tägliche lokale Sicherung (90 Tage). Der Nutzer hat entschieden: **selbstständig weitermachen, ohne Rückfragen, nach jeder Phase committen und pushen.**
Sprache und Format: Deutsch (Schweiz) und Englisch, nie «ß», Datum `dd.MM.yyyy HH:mm`, Zahlen Schweizer Format (Tausendertrenner ’).

## Erledigt (auf `main`, gepusht)

- **Phase 1 Infrastruktur:** Monorepo, FastAPI, Auth (Argon2id, rotierende Refresh-Tokens, Einladungen), Docker Compose, CI/GHCR (Tests, pip-audit, Trivy, Build `linux/amd64`).
- **Phase 2 Health Sync:** Sync-API (idempotente Batches, Dedup, Löschungen, Anker), Datenkatalog (`packages/health-catalog`, 193 Typen), iOS-App `apps/ios` (Paket `HealthSyncKit`, 93 Swift-Tests, Simulator-Build grün). Bundle-ID `ch.rolfwalker.healthsync`, Team `9XZWUZ7Z26` (siehe Memory `reference-apple-team-bundle-ids`).
- **Phase 3 Web-PWA:** React/Vite/Tailwind, Dashboard mit Widgets, Gesundheit, Einstellungen, Admin, Dark/Light, de/en, Offline-Hinweis, Update-Erkennung, Opt-in-Offline-Speicher. Refresh-Token als HttpOnly-Cookie.
- **Phase 4:** Workouts, GPS-Routen (MapLibre; Apple Karten per MapKit JS mit Rückfall, Schlüssel fehlt noch), Aktivitätsringe, EKG, Schlafanalyse, Analysen (Statistik, Korrelation, Export), iOS-Adapter. Matrix: `docs/HEALTHKIT_COMPATIBILITY.md`.
- **Familienfreigaben** (Backend und Web), Datenexport und Kontolöschung mit Löschprotokoll, Row-Level-Security-**Grundlage** (Code, Rolle `health_app`, Test gegen PostgreSQL), Backup/Restore-Skripte mit Selbsttest, Leistungsmessung (`docs/PERFORMANCE.md`), Dokumente `docs/SECURITY.md`, `BACKUP.md`, `DEPLOYMENT.md`, `MAPS.md`, `DEMO.md`.
- Lokal zuletzt grün: 83+ Backend-Tests (SQLite und PostgreSQL 17), Ruff, 32 Web-Unit-Tests, 36+ Playwright-E2E, 93 Swift-Tests.

## Offene Arbeit: Phase 5 (nicht abgeschlossen) und Phase 6

Zwei Hintergrund-Agenten arbeiteten parallel (sie enden mit dieser Sitzung; ihre Zwischenstände sind im Arbeitsverzeichnis uncommittet und zusätzlich auf dem Branch **`wip/phase5-agents`** gesichert; `main` enthält davon nichts):

1. **KI** (Gateway OpenAI/Anthropic/Ollama, Agent-Schleife, Werkzeuge, Zustimmung, Admin-Panel, Chat-Seite): Dateien `services/api/health_api/ai/`, `models_ai.py`, `schemas_ai.py`, `routers/ai.py`, `routers/admin_ai.py`, `alembic/versions/0005_ai.py`, `tests/test_ai_*.py`, `apps/web/src/components/ai/`, `pages/AssistantPage.tsx`, `pages/AdminAiPanel.tsx`, `i18n/*.ai.json`, `docs/AI.md`.
2. **Berichte/Benachrichtigungen/Ziele/Push** (PDF/CSV/JSON, Zeitpläne im Worker, Glocke, Web Push mit VAPID, Service Worker `src/sw.ts` mit `injectManifest`): `reporting/`, `notify/`, `models_reports.py`, `models_notify.py`, `schemas_*.py`, `routers/reports.py|notifications.py|goals.py|push.py`, `0006_reports_notifications.py`, `worker.py`, `vite.config.ts`, `tests/test_reports_*|test_notify_*|test_goals_*`, Web-Seiten und `docs/REPORTS_NOTIFICATIONS.md`.

**Nächste Schritte (Reihenfolge):**
1. `git fetch && git checkout -b weiter origin/main && git merge origin/wip/phase5-agents` (oder Dateien übernehmen). Prüfen, was fertig ist: Ruff, `pytest`, `npx tsc --noEmit`, `npx vitest run`, `npx playwright test`. Fehlendes fertigstellen. Beachte: Der Build war zeitweise wegen des Service-Worker-Umbaus (`vite.config.ts`/`sw.ts`) rot.
2. **Alembic-Köpfe zusammenführen:** Es gibt parallele Zweige `0005` (KI), `0006` (Berichte), `0007` (Freigaben), alle mit `down_revision="0004"`. Merge-Revision `0008` erzeugen (`alembic merge`), danach Migration **`0009` Row-Level-Security**: Rolle `health_app` existiert über `infrastructure/postgres/init-roles.sh`; Migration soll `GRANT … ON ALL TABLES` (falls Rolle existiert) und für `health_api.rls.rls_tables()` die Richtlinien `policy_sql()` anlegen (nur PostgreSQL). Test ergänzen: für jede Tabelle in `rls_tables()` existiert eine Richtlinie in `pg_policies` und `relrowsecurity` ist wahr. Danach `docs/SECURITY.md` gegenprüfen (dort wird RLS als aktiv beschrieben). Tests laden mit `alembic upgrade heads`; nach dem Merge reicht `head`.
3. Generischer Löschtest (`tests/test_account.py`) und Export (`SKIP_TABLES`, `SECRET_COLUMNS` in `health_api/account.py`) mit den neuen Tabellen laufen lassen; Geheimnisse (z. B. KI-Schlüssel, Push-Schlüssel, VAPID) dürfen nie im Export stehen.
4. CSP-E2E (`apps/web/e2e/csp.spec.ts`) laufen lassen, sobald der Build wieder grün ist (Inline-Skript wurde in `public/theme-init.js` ausgelagert; Service Worker und MapKit brauchen `worker-src blob:` bzw. `script-src https://cdn.apple-mapkit.com`, siehe `infrastructure/nginx/web.conf`).
5. **CI prüfen** (https://github.com/rolfwalker71-commits/HealthDashboard/actions): Neue Jobs `test-backup` (Skripte laufen in `postgres:17-alpine`/BusyBox, lokal nur auf macOS getestet) und `smoke-deploy` (startet den ganzen Stack aus den GHCR-Images mit `scripts/deploy.sh`; noch **nie gelaufen**). Fehler beheben.
6. Phase 6 abschliessen: `PROGRESS.md`, `DECISIONS.md` (RLS, Freigaben, Karten, Backup, Löschprotokoll), `TESTING.md` (aktuelle Zahlen), `ARCHITECTURE.md` und `IMPLEMENTATION_PLAN.md` auf den Endstand bringen. Versions-Tag `v1.0.0` erst setzen, wenn CI komplett grün ist.

## CI-Hinweise

- «Cancelled»-Läufe stammten von der Concurrency-Einstellung (wartende Läufe wurden verworfen); seit 09.10.2026 20:30 hat jeder Commit einen eigenen Lauf.
- Ein Lauf scheiterte nur an einem vorübergehenden Docker-Hub-Fehler (`502 Bad Gateway` beim Abruf des Basisimages), nicht an unserem Code: bei Wiederholung grün. Bei Bedarf Wiederholungslogik für den Build-Schritt ergänzen.

## Nicht getestet (ehrlich festhalten)

Echtes iPhone und echte HealthKit-Daten, Background Delivery/BGTasks, Deployment auf dem echten Proxmox-LXC (Compose, GHCR-Zugriff, `deploy.sh`, `restore.sh`), Apple-Karten mit echtem MapKit-Schlüssel (Nutzer muss `.p8`, Key ID, Maps ID im Developer-Konto erzeugen, siehe `docs/MAPS.md`), echte KI-Anbieter, Web Push auf iOS, Lastverhalten mit mehreren Benutzern, unabhängiges Sicherheits-Audit.
Bekannte Einschränkungen: Der Server aktualisiert bereits übertragene Workouts nicht (erste Fassung bleibt). Jede Neuanmeldung der iOS-App registriert ein neues Gerät.

## Wichtige Entscheidungen (Kurzfassung, Details in `DECISIONS.md`)

Docker nur auf dem Server, nie lokal. Kumulative Tageswerte: pro Tag eine primäre Quelle (Watch bevorzugt). Schlaf: pro Sitzung eine primäre Quelle, Nacht = Tag des Aufwachens. Routen als lat/lon-Spalten (PostGIS bleibt für später). Kartenanbieter konfigurierbar. KI standardmässig aus, mit widerruflicher Zustimmung. Admins sehen keine Gesundheitsdaten. Freigaben nur innerhalb der Familie, GPS als eigene Kategorie. Löschprotokoll ausserhalb der Datenbank, wird nach Restore erneut angewendet.

## Arbeitsumgebung (flüchtig, bei Bedarf neu aufbauen)

- Python 3.13 per `uv`: `~/Library/Python/3.9/bin/uv venv --python 3.13 /tmp/hd-venv && ~/Library/Python/3.9/bin/uv pip install --python /tmp/hd-venv/bin/python -e "services/api[dev]"`.
- Lokales PostgreSQL 17 (Homebrew): `LC_ALL=en_US.UTF-8 pg_ctl -D /tmp/pgdata -o "-p 5433 -k /tmp" start`; Tests: `TEST_DATABASE_URL=postgresql+asyncpg://postgres@127.0.0.1:5433/health_test pytest`.
- Demo mit synthetischen Daten: `docs/DEMO.md` (lokaler Server Port 8000, Vite Port 5173).
- Kein Docker lokal. GitHub-Actions-Ergebnisse liest man über den angemeldeten Browser-Bereich (`gh` hat keinen Actions-Zugriff); Fehlertexte stehen in den Annotationen der Job-Seite.
- Zugriff auf andere Repos des Nutzers (z. B. `OneHub`) per `gh api` ist möglich; Team-/Bundle-IDs stehen im Memory.
