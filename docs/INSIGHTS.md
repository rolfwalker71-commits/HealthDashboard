# Auswertungen: Tagesform, Wochenrückblick, Belastung, Zusammenhänge, Notizen

Alles ist **rein statistische Orientierung** am eigenen Normalbereich und keine medizinische Beurteilung. Die Endpunkte lesen Daten
freigabegeprüft (`owner`-Parameter wie bei den übrigen Datenendpunkten); Notizen sind nur für die eigene Person.

| Endpunkt | Inhalt |
|---|---|
| `GET /api/v1/insights/daily-form?date=` | Tagesform 0–100 (50 = wie üblich), Einzelwerte mit Abweichung, Vortag, auffällige Entwicklungen |
| `GET /api/v1/insights/training-load?weeks=` | Wochenbelastung, Verhältnis 7 Tage / Ø 4 Wochen, Ruhetage |
| `GET /api/v1/insights/correlations?days=` | Automatisch gefundene Zusammenhänge (|r| ≥ 0,4, p ≤ 0,05, ≥ 20 Tage) |
| `GET /api/v1/insights/weekly-summary?week_start=` | Wochenrückblick (Montag bis Sonntag) mit Vorwochenvergleich |
| `GET/POST/PUT/DELETE /api/v1/annotations` | Eigene Notizen/Ereignisse zu Tagen (Migration `0010`, mit Row-Level-Security) |

## Berechnung

- **Tagesform:** Je Wert (Ruhepuls niedriger = besser, HRV, Schlafdauer, Schritte höher = besser) der z-Wert gegenüber den 28 Tagen davor
  (mindestens 7 Tage Verlauf), begrenzt auf ±2, als `50 + 25 × z`. Gesamtwert = gewichtetes Mittel (30/30/25/15 %) der vorhandenen Werte, mindestens zwei.
  Schritte des heutigen Tages zählen nicht (unvollständig).
- **Belastung:** `Minuten × (Ø-Puls / 190)² × 2`, ohne Puls Faktor 0,65. Verhältnis = Belastung der letzten 7 Tage / (Belastung der letzten 28 Tage ÷ 4);
  ab 21 Tagen Verlauf. Zonen: niedrig < 0,8, ausgewogen 0,8–1,3, erhöht 1,3–1,5, stark erhöht > 1,5. Grobe Schätzung.
- **Wochenrückblick als Mitteilung:** Art `weekly_summary`, Worker `weekly_summaries` (stündlich zur Minute 25), montags ab 07:00 in der Zeitzone der Person,
  einmal je Woche (Dedupe-Schlüssel). Push-Text ohne Gesundheitswerte. In den Einstellungen abschaltbar.
- **Richtwertbänder** im Diagramm (Ruhepuls 60–100 /min, Atemfrequenz 12–20 /min) sind Erwachsenen-Richtwerte und nur Orientierung.

## Oberfläche

Dashboard (Tagesform, Wochenrückblick, Vergleich mit Vorperiode, globaler Zeitraum, Vorlagen), Gesundheit (Kalender-Heatmap, Ereignisse, Ausreisser, CSV),
Aktivitäten (Trainingsbelastung), Analysen (auffällige Zusammenhänge), Familie (nur wenn Daten mit mir geteilt werden, nur freigegebene Bereiche).
