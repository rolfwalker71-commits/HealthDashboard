# Health Sync für Android

Schlanke App wie die iOS-Version: Anmeldung am eigenen Server, Freigaben in Health Connect, Synchronisation. Keine Analysen.
Kotlin, Jetpack Compose, `connect-client`. Paket `ch.rolfwalker.healthsync`, minSdk 28, targetSdk 36.

## Befehle

```bash
# Java 21, Android-SDK unter ~/Library/Android/sdk (local.properties)
cd apps/android
./gradlew testDebugUnitTest assembleDebug      # Tests und Debug-APK
./gradlew assembleRelease                      # signierte APK (braucht keystore.properties)
sh scripts/release.sh "Was ist neu"            # GitHub-Release mit APK und icon.png (Arbeitsverzeichnis sauber, gepusht)
```

**Signierschlüssel sichern:** `healthsync-release.jks` und `keystore.properties` liegen nur lokal (nicht in Git).
Ohne sie lassen sich installierte Apps nicht mehr aktualisieren.

## Aufbau

- `core/` HTTP-Client (rotierende Refresh-Tokens), Tokens mit Keystore verschlüsselt, Fortschritt in SharedPreferences
- `health/` Mapping Health Connect → Servertypen (`Mapping.kt`), Lesen und Änderungen (`HealthConnectSource.kt`)
- `sync/` `SyncEngine` (ohne Gerät testbar), WorkManager-Auftrag etwa stündlich
- `ui/` ein Bildschirm; Texte de und en
- `src/debug/` `SeedActivity` schreibt synthetische Testdaten (nur Debug; zweiter Eintrag im Launcher)
- `assets/catalog.json` erzeugt `packages/health-catalog/generate.py`, nie von Hand ändern

## Testen im Emulator

Lokales Backend wie in `docs/DEMO.md`; in der App als Server `http://10.0.2.2:8000`. http ist nur für private Netzadressen erlaubt.

## Grenzen

- Kein EKG, keine Aktivitätsringe, keine Stehstunden, keine Symptome (Health Connect liefert sie nicht bzw. sie sind nicht umgesetzt).
- Nicht umgesetzt: Hauttemperatur, Zyklusdaten, Achtsamkeit, Geschwindigkeit, Leistung, Gesamtenergie, Widget, Geräteverwaltung in der App.
- GPS-Routen anderer Apps brauchen je Training eine Freigabe (Taste «Trainingsroute freigeben»).
- Ungenutzte Änderungs-Tokens verfallen nach 30 Tagen; dann wird neu gelesen. Löschungen aus der Lücke fehlen.
- Die CI baut die App nicht; Releases entstehen lokal.
