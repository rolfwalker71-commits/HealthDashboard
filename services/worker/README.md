# Worker

Der Worker nutzt denselben Python-Code wie die API (`services/api/health_api/worker.py`),
wird aber als eigenes Image `health-worker` gebaut (`infrastructure/docker/worker.Dockerfile`).
Phase 1: nächtliche Bereinigung abgelaufener Sitzungen, Einladungen und Zurücksetzen-Tokens.
