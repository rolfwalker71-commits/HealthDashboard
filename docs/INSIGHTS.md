# Auswertungen: Tagesform, Wochenrückblick, Belastung, Zusammenhänge, Notizen

Alles ist **rein statistische Orientierung** am eigenen Normalbereich und keine medizinische Beurteilung. Die Endpunkte lesen Daten
freigabegeprüft (`owner`-Parameter wie bei den übrigen Datenendpunkten); Notizen sind nur für die eigene Person.

| Endpunkt | Inhalt |
|---|---|
| `GET /api/v1/insights/daily-form?date=` | Tagesform 0–100 (50 = wie üblich), Einzelwerte mit Abweichung, Vortag, auffällige Entwicklungen |
| `GET /api/v1/insights/training-load?weeks=` | Wochenbelastung, Verhältnis 7 Tage / Ø 4 Wochen, Ruhetage |
| `GET /api/v1/insights/correlations?days=` | Automatisch gefundene Zusammenhänge (|r| ≥ 0,4, p ≤ 0,05, ≥ 20 Tage) |
| `GET /api/v1/insights/checkup` | **Check-up** über alle nicht sensiblen Bereiche: Befunde mit Schweregrad, Belegen und Hilfestellungen, Status je Bereich |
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

## Check-up (`health_api/checkup.py`)

Regelbasiert, ohne KI-Anbieter und ohne neue Tabelle. Er liest 26 nicht sensible Messwerte aus den Bereichen Herz, Erholung, Atmung, Schlaf,
Bewegung, Körper, Mobilität und Gehör plus Trainingsbelastung und beantwortet «Was ist auffällig, und was hilft?».

- **Entwicklung:** 7 Tage (bei seltenen Messwerten wie Gewicht, VO₂max oder Gangsicherheit 14 bzw. 28 Tage) gegen den eigenen Verlauf davor
  (bis 130 Tage), Abweichung in Standardabweichungen (> 2 und eine Mindestabweichung je Messwert, damit Kleinigkeiten nicht auffallen). Ungünstige Richtung = «Beachten», günstige = «Läuft gut».
  Summenwerte (Schritte, Trainingsminuten) zählen ohne den unvollständigen heutigen Tag.
- **Richtwerte** (Erwachsene, Orientierung): Sauerstoffsättigung < 94 % / < 92 %, Ruhepuls > 100, Blutdruck ≥ 140/90, Atemfrequenz im Schlaf > 20,
  Schlaf < 6 h / < 5 h, Schritte < 5’000, Gehgeschwindigkeit < 1,0 / < 0,8 m/s, Gangsicherheit < 40 % / < 20 %, Kopfhörerpegel ≥ 80 dB, Belastungsverhältnis > 1,3 / > 1,5,
  kein Ruhetag in 7 Tagen, Schlafzeiten-Streuung ≥ 75 min. Bei den medizinisch getönten Werten steht «Mit einer Ärztin oder einem Arzt besprechen» (`see_doctor`).
- **Muster über Bereiche:** Weichen mindestens zwei von Ruhepuls, HRV, Atemfrequenz, Handgelenktemperatur, Schlafdauer und Schlafeffizienz gleichzeitig
  ungünstig ab, entsteht ein Befund «Erholungslücke» (ab drei «genauer ansehen»); zwei günstige Herz-Werte ergeben «Fitness steigt».
- **Ereignisse** der Uhr in 30 Tagen (unregelmässiger Rhythmus, hohe/niedrige Herzfrequenz) und **Datenlücken** (Schritte, Ruhepuls oder Schlaf seit
  mehr als 4 Tagen ohne Daten, obwohl zuvor regelmässig) werden gemeldet. Fehlende Daten sind «keine Daten», nie «in Ordnung».
- **Antwort:** `findings[]` (`id`, `area`, `kind`, `severity` = attention | notice | info | positive, `metrics`, `types`, `evidence`, `advice[]`, `see_doctor`),
  `areas[]` (Status ok | notice | attention | no_data), `coverage`. Die Texte zu `id` und `advice` sind feste Übersetzungen in der Weboberfläche (`checkup.*`).
- Freigabe: nur Bereiche, die der anfragenden Person freigegeben sind (wie die übrigen Auswertungen); der Coach nutzt immer den eigenen Zugriff.

## Oberfläche

Dashboard (Tagesform, Wochenrückblick, Check-up, Vergleich mit Vorperiode, globaler Zeitraum, Vorlagen), Gesundheit (Kalender-Heatmap, Ereignisse, Ausreisser, CSV),
Aktivitäten (Trainingsbelastung), Analysen (auffällige Zusammenhänge), Familie (nur wenn Daten mit mir geteilt werden, nur freigegebene Bereiche).
