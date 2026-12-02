# Architektur

**Leitprinzip: Native iOS-App = HealthKit. Web-PWA = Dashboards, Analysen, KI, Berichte, Freigaben, Administration.**

```
Apple Watch / iPhone → HealthKit → Health Sync App → HTTPS/REST → FastAPI → PostgreSQL (PostGIS)
                                                              ↘ Redis ↘ Worker (arq)
Wear OS / Android → Health Connect → Health Sync (Android) → HTTPS/REST → FastAPI
Browser / installierte PWA → Nginx Proxy Manager (HTTPS) → web (Nginx) → /api → FastAPI
```

Die Health Sync App ist die einzige Brücke zu HealthKit; HealthKit bleibt die führende Quelle.
Sie ist bewusst schlank: Anmeldung, Berechtigungen, Import, Synchronisation, Synchronisationsmonitor,
Geräteverwaltung, Einstellungen und ein Knopf «Health Analytics öffnen».
Die PWA ist die zentrale Oberfläche (React, TypeScript, Vite, Tailwind, MapLibre, Service Worker, Manifest).

## Datenschutz in der PWA

Der Service Worker cached nur statische Ressourcen (App-Shell). API-Antworten mit Gesundheitsdaten werden nie
im Browser-Cache abgelegt; Token liegen nicht in `localStorage`. Bei der Abmeldung werden lokale Daten gelöscht.
«Health Analytics öffnen» in der App öffnet die HTTPS-Adresse; die Anmeldung erfolgt regulär auf der Webseite,
ohne Tokens in URLs.

## Komponenten (Phase 1)

- **api** (`health_api`): FastAPI, SQLAlchemy 2 (async), Alembic, Argon2id, JWT-Access-Tokens (15 min), rotierende Refresh-Tokens.
- **worker**: arq, Wartungsjob (abgelaufene Sitzungen/Einladungen/Reset-Tokens).
- **web**: Nginx, liefert die PWA (in Phase 1 nur Platzhalter) und leitet `/api/` an die API weiter.
- **db**: PostgreSQL 17 + PostGIS. **redis**: Rate-Limiting, Job-Queue. Beide nur im internen Docker-Netz.

## Authentifizierung und Sitzungen

- Registrierung nur per Admin-Einladung (Token einmalig, nur als SHA-256-Hash gespeichert).
- Jede Anmeldung erzeugt eine *Kette* (`chain_id`); jeder Refresh ersetzt das Token. Wird ein bereits
  rotiertes Token erneut vorgelegt, wird die ganze Kette widerrufen (Diebstahlerkennung).
- Access-Tokens enthalten die `chain_id`; bei jedem Request wird geprüft, ob die Kette aktiv ist. Dadurch wirken
  Abmeldung, Gerätewiderruf, Passwortwechsel und Deaktivierung sofort.
- Login-Rate-Limit pro IP und pro E-Mail (Redis); Timing-Angleich bei unbekannten Konten.
- Administratoren verwalten Konten, erhalten dadurch aber keinen Zugriff auf Gesundheitsdaten.

## Datenmodell

Phase 1: `users, families, family_members, invitations, devices, sessions, password_resets, audit_events,
system_settings`. Seither ergänzt (Migrationen 0002–0009): Gesundheits- und Sync-Tabellen, Aggregate, Dashboards, Workouts/Routen/EKG,
KI (`ai_*`), Berichte, Benachrichtigungen, Push-Abonnements, Ziele, `sharing_grants`. Tabellen mit `user_id` sind durch
Row-Level-Security geschützt (Migration 0009, `health_api/rls.py`); die API verbindet als Rolle `health_app`.
Alle Zeitstempel: `timestamptz`, UTC. `audit_events` enthalten nie Gesundheitsdaten.

## Technische Risiken (Analyse)

| Bereich | Risiko | Gegenmassnahme |
|---|---|---|
| HealthKit | Hintergrundausführung nicht garantiert; Daten bei gesperrtem Gerät nicht lesbar | Sync zusätzlich bei Start/Vordergrund/Netz/manuell; Anker erst nach Server-Bestätigung |
| HealthKit | Gelöschte Samples nur über Anchored Queries sichtbar | `sync_deletions`, Anker pro Gerät und Typ |
| HealthKit | Überschneidungen iPhone/Watch/Drittanbieter | Dedup per Sample-UUID plus fachliche Quellenpriorisierung bei Aggregation |
| HealthKit | Klinische Daten (Health Records) unterliegen Apple-Bedingungen | Kompatibilitätsmatrix; standardmässig lokal behalten, nie ungeprüft an KI |
| Datenschutz | GPS-Routen sehr sensibel | Keine Familienfreigabe per Default, eigene Freigabe-Kategorie |
| Sync | Doppelte/unterbrochene Uploads | Idempotente Batches mit Batch-ID, Unique-Constraints |
| Docker/LXC | Docker im unprivilegierten LXC braucht `nesting=1` (und ggf. `keyctl=1`) | In DEPLOYMENT.md dokumentiert |
| CI | Keine echten Daten, keine Secrets in Images | Synthetische Daten; Secrets nur zur Laufzeit per `.env` |
| Backup | Nur lokal: kein Schutz bei Host-Ausfall | Bewusste Entscheidung des Betreibers, dokumentiert |
