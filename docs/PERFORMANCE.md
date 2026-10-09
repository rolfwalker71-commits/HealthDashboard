# Leistung

Gemessen am 09.10.2026 auf einem MacBook (Apple Silicon), PostgreSQL 17.11 lokal, API mit uvicorn (1 Prozess), SQLite-freie Messung, **synthetische Daten**: 1’445’635 Messwerte (Puls alle 2 Minuten über 3,75 Jahre sowie Schritte und aktive Energie im 5-Minuten-Raster; Tabelle 536 MB).

| Vorgang | Dauer |
|---|---|
| Zeitreihe (Tagesaggregate) Schritte 1 Jahr, Wochen / alles, Monate | 5 ms / 8 ms |
| Zeitreihe Puls alles, Tage (rund 1’300 Punkte) | 11 ms |
| Rohwerte eines Tages | 7 ms |
| Mehrfachreihen-Analyse (2 Reihen, 1 Jahr) / Korrelation | 15 ms / 16 ms |
| Typen mit Daten (`GROUP BY` über alle Messwerte) | 59 ms |
| Letzter Messwert | 43 ms |
| Synchronisationsstatus | 232 ms |
| Alle Tagesaggregate aus Rohdaten neu berechnen | 4,0 s |
| Datenexport (ZIP, 97 MB, 1,4 Mio. Zeilen), Speicherspitze | 15 s, 200 MB (Streaming) |
| Upload (Synchronisation), 500 / 2’000 / 5’000 Messwerte je Batch | 0,07 s / 0,18 s / 0,35 s (≈ 7’000–14’000 Messwerte/s) |

Folgerungen: Dashboards und Analysen lesen nur die kleinen Tagesaggregate und bleiben unabhängig von der Rohdatenmenge schnell. Ein vollständiger historischer Import von 1,5 Mio. Messwerten dauert serverseitig etwa 2 Minuten; die Geschwindigkeit der iPhone-App (HealthKit-Lesen, Netzwerk) ist der begrenzende Faktor. Die Aggregate werden bei jedem Upload für die betroffenen Tage neu berechnet und sind jederzeit aus den Rohdaten reproduzierbar (`POST /api/v1/data/rebuild`).

Nicht gemessen: Last mit mehreren gleichzeitigen Benutzern, Latenz über das Netzwerk, Verhalten auf dem Proxmox-LXC (abhängig von dessen Ressourcen), Row-Level Security im Dauerbetrieb.

Wiederholen: Datenbank anlegen, `alembic upgrade heads`, Daten per SQL erzeugen (`generate_series`, siehe Messprotokoll in `docs/PERFORMANCE.md`-Abschnitt oben), danach die Endpunkte mit `curl -w "%{time_total}"` aufrufen.
