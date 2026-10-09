# Lokale Demo (nur Entwicklung)

Zum Ausprobieren der Web-Oberfläche mit **synthetischen** Daten (keine echten Gesundheitsdaten). Läuft nur auf dem Entwicklungsrechner.

## Zugang der Demo

- Adresse: http://127.0.0.1:5173
- E-Mail: `demo@example.com`
- Passwort: `demo-passwort-12345`

Das Konto ist nur für diese lokale Demo gedacht (Wegwerf-Datenbank unter `/tmp/demo`). Auf dem echten Server gilt es nicht.

## Demo starten

```bash
# 1. Backend (SQLite, Wegwerf-Datenbank)
cd services/api
export HEALTH_SECRET_KEY=demo-secret-key-demo-secret-key-0123456789 \
       HEALTH_DATABASE_URL=sqlite+aiosqlite:////tmp/demo/demo.db HEALTH_COOKIE_SECURE=false \
       HEALTH_BOOTSTRAP_ADMIN_EMAIL=demo@example.com HEALTH_BOOTSTRAP_ADMIN_PASSWORD=demo-passwort-12345
mkdir -p /tmp/demo && alembic upgrade heads
python -c "import uvicorn; from health_api.main import create_app; from health_api.ratelimit import MemoryRateLimiter; uvicorn.run(create_app(limiter=MemoryRateLimiter()), port=8000)"

# 2. Demodaten einspielen (anderes Terminal)
python3 scripts/seed_demo.py http://localhost:8000 demo@example.com demo-passwort-12345

# 3. Web-Oberfläche
cd apps/web && npx vite --port 5173
```

## Echter Server (Proxmox)

Dort gibt es kein Demo-Konto. Der erste Administrator entsteht beim allerersten Start aus `HEALTH_BOOTSTRAP_ADMIN_EMAIL` und `HEALTH_BOOTSTRAP_ADMIN_PASSWORD` in der `.env` (siehe `docs/DEPLOYMENT.md`). Alle weiteren Personen werden unter Einstellungen → Administration per Einladung angelegt.
