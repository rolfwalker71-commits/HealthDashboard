# Oberfläche: «Farbfelder», Erklärungen und Coach

Entscheidungen 37–42 in `DECISIONS.md`. Alle Zahlen und Texte folgen den globalen Regeln: Schweizer Rechtschreibung, Datum `dd.mm.yyyy`, Zeit `hh:mm`.

## Gestaltung

- **Fläche und Karten:** neutraler Grund, weisse Karten ohne Rand, Rundung 22 px. Schlüssel in `apps/web/src/index.css` (hell und dunkel).
- **Farbfelder:** Ein Bereich = eine kräftige Fläche mit weisser Schrift (`.tile`). Die Farben je Bereich stehen in `apps/web/src/lib/colors.ts` (`solidColor`); Text auf hellem Grund nutzt `inkColor` (CSS-Variablen `--ink-*`, folgen hell/dunkel).
- **Schrift:** Zahlen und Titel in Big Shoulders Display, Text in Hanken Grotesk, beide lokal über `@fontsource-variable` gebündelt (kein Google Fonts).
- **Navigation:** Pillen oben (Desktop), Tab-Leiste unten (Smartphone). Der Coach hat einen eigenen Knopf in der Kopfleiste.
- **Bewegung:** Verläufe «wischen» einmal ein, Karten heben sich beim Überfahren. Beides entfällt bei `prefers-reduced-motion`.

## Dashboard

Begrüssung nach Tageszeit, Tagesform als grosses Farbfeld (Farbe folgt dem Wert, mit Satz «was zieht die Form runter» und den vier Einzelwerten). Rechts daneben, von oben nach unten: Wochenrückblick, **«Heute»** (Schritte bisher, Schlaf der letzten Nacht, Gewicht mit letzter Messung, Aktivitätsringe) und die Coach-Kachel (nur bei aktiver KI). Fehlen Daten, entfällt die jeweilige Kachel. Danach folgen die frei einstellbaren Widgets. Kennzahlen, Verläufe und Schlaf sind Farbfelder, Ringe, Workouts und Ziele weisse Karten.

**Check-up:** Unter diesen Kacheln steht eine weisse Karte «Check-up» (Datenquelle `GET /insights/checkup`, `docs/INSIGHTS.md`): Statuschips je Bereich
(Herz, Erholung, Schlaf …; Farbe immer mit Text), die wichtigsten Auffälligkeiten mit «Was helfen kann» und gegebenenfalls dem Hinweis auf ärztliche
Abklärung, «Das läuft gut» und die Zahl der ausgewerteten Messwerte. Mehr als vier Befunde klappen auf. Mit aktiver KI führt «Mit dem Coach besprechen»
in den Coach. Ohne ausgewertete Daten entfällt die Karte; sie funktioniert ohne KI-Anbieter.

## Gesundheit

- Jede Messgrösse zeigt Wert, Abweichung und einen kleinen Verlauf mit üblichem Bereich, ohne aufklappen.
- Zeitraum (7 Tage, 30 Tage, 90 Tage, 1 Jahr), Darstellung (Kacheln, Zeilen) und Sortierung (nach Bereich, nach Auffälligkeit) werden im Browser gemerkt.
- In der Zeilenansicht gilt eine **gemeinsame Zeitachse**: Fährt man über einen Verlauf, springen alle Zeilen der Kategorie auf denselben Tag. In Kacheln gilt das je Kachel.
- «Heute ungewöhnlich»: bis zu vier Werte mit der grössten Abweichung (|z| ≥ 1) vom eigenen Schnitt der letzten 28 Tage.
- Klick auf eine Kachel öffnet das **Fly-in**: aktueller Wert, Verlauf mit Zeitraum, Intervall, Vorperiode und Ausreissern, Kennzahlen, Kalender-Heatmap, Erklärung, «Den Coach fragen» und «Vollständige Seite».

## Erklärungen

Das Lexikon liegt in `apps/web/src/i18n/de.glossary.json` und `en.glossary.json` (`glossary.group.*`, `glossary.metric.*`, `glossary.term.*`). Es ist redaktionell und braucht keine KI.

- **Kategorie:** «?» neben jeder Überschrift öffnet Einleitung, «So liest du die Verläufe», «Wann ärztlicher Rat sinnvoll ist» und die enthaltenen Messwerte (je ein Klick zur Messgrösse).
- **Messwert:** Abschnitt «Was bedeutet das?» im Fly-in und auf der Detailseite: was gemessen wird, wie man den Wert liest, was ihn beeinflusst.
- **Begriffe:** Tagesform, üblicher Bereich, Abweichung, Trend, Heatmap, Trainingsbelastung, Messwerte, Quellen.
- Richtwerte sind als «Richtwert» gekennzeichnet; wo kein anerkannter Wert existiert, verweist der Text auf den eigenen Normalbereich.
- **Pflege:** Neue Messgrössen im Katalog brauchen einen Eintrag (`what` genügt); der Test `src/i18n/glossary.test.ts` schlägt sonst fehl.

## Coach

- Öffnet als Fly-in von überall (Kopfleiste, Dashboard-Kachel, «Den Coach fragen» bei Messwerten, Kategorien und Begriffen). Aus einer Erklärung heraus wird die Frage mit dem passenden Kontext sofort gestellt.
- Läuft über den bestehenden KI-Agenten (`docs/AI.md`, Abschnitt «Coach»): gleiche Zustimmung, gleiche Werkzeuge, gleiche Grenzen. Ohne eingerichtete KI erklärt das Fly-in, warum der Coach nicht antwortet; die Erklärungen funktionieren trotzdem.
- Das Gespräch wird im Browser fortgesetzt (Konversations-Kennung in `localStorage`), «Neues Gespräch» beginnt neu. Alle Gespräche erscheinen auch unter «KI-Assistent».
- Keine Diagnosen und keine Ernährungspläne. Der Hinweis «Keine Diagnose» steht immer im Fly-in.
