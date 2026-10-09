# Health Sync (iOS)

Schlanke native App: **nur** HealthKit-Anbindung. Dashboards, Analysen und Benutzerverwaltung liegen in der Web-PWA.

## Aufbau
- `HealthDashboard.xcodeproj` – App-Target (SwiftUI, Swift 6, iOS 17+). Quellen in `HealthDashboard/` (synchronisierte Gruppe).
- `HealthSyncKit/` – lokales Swift-Package mit der gesamten testbaren Logik (Katalog, DTOs, `APIClient`, `KeychainStore`, `SyncStore`, `SyncEngine`, `HealthKitService` samt Adaptern).
  `Resources/catalog.json` wird von `packages/health-catalog/generate.py` erzeugt und nie von Hand geändert.
- `Config/Info.plist` – Hintergrundmodi, BGTask-Identifier, ATS für lokale Testadressen.
- `HealthDashboard/Localizable.xcstrings`, `InfoPlist.xcstrings` – Deutsch (Schweiz) und Englisch; Sprache System/Deutsch/Englisch einstellbar.

## Bauen und testen
```
cd apps/ios/HealthSyncKit && swift test
cd apps/ios && xcodebuild -project HealthDashboard.xcodeproj -scheme HealthDashboard \
  -destination 'platform=iOS Simulator,name=iPhone 17' build
```

## Auf einem echten iPhone
1. In Xcode Target «HealthDashboard» > Signing & Capabilities: eigenes Team wählen (im Projekt ist bewusst keines gesetzt).
2. Bundle-ID ist `ch.rolfwalker.healthsync`, Team `9XZWUZ7Z26` (automatische Signierung); bei Bedarf anpassen. Dann auch die BGTask-Identifier in `Config/Info.plist` und `BackgroundScheduler.swift` (Präfix) angleichen.
3. Capabilities HealthKit (mit Background Delivery) und Background Modes sind in `HealthDashboard.entitlements` bzw. `Info.plist` vorbereitet.

## Funktionsweise der Synchronisation
Pro Datentyp: ausstehende Batch-Dateien senden, dann Seiten (2000) per `HKAnchoredObjectQueryDescriptor` lesen, jede Seite als Datei in Application Support sichern, hochladen und erst nach Serverantwort (auch `duplicate:true`) den Anker bestätigen. Zustand liegt komplett auf Platte. Abmelden mit anderem Konto/Server setzt den Zustand zurück.

## Spezialadapter (Phase 4)
Katalogtypen mit `sync: "adapter"` haben einen eigenen Upload, laufen aber durch dieselbe Pipeline (Batch-Dateien, Anker erst nach Serverbestätigung, Idempotenz über `batch_id`). Der Schlüssel für Anker und Status ist der Katalog-Identifier.

| Typ | Endpunkt | Lesen | Batch |
|---|---|---|---|
| `HKWorkoutType` | `POST /sync/workouts` | `HKAnchoredObjectQueryDescriptor`; Statistiken aus `workout.allStatistics` (Katalog-Einheiten); Distanz, Energie, Puls und Höhenmeter (Metadaten) werden zusätzlich als eigene Felder gesendet | 25 Workouts |
| `HKWorkoutRoute` | `POST /sync/workouts/{uuid}/route` | `HKWorkoutRouteQueryDescriptor` je Workout; nur Punkte mit `horizontalAccuracy >= 0` | Blöcke zu 2000 Punkten (`offset` = Index des ersten Punkts) |
| `HKElectrocardiogramType` | `POST /sync/ecg` | Anchored Query; Spannungen per `HKElectrocardiogramQueryDescriptor` in Mikrovolt; Symptome nur, wenn der Nutzer sie zugeordnet hat | 10 EKGs |
| `HKActivitySummaryType` | `POST /sync/activity-summaries` | kein Anchored Query: `HKActivitySummaryQueryDescriptor` über Datumsbereiche | ein Block (31 Tage) |

- **Routen** gehören zum Workout-Batch: Nach dem Workout-POST werden die Routenblöcke als Dateien (`queue/HKWorkoutRoute/`) gesichert und einzeln hochgeladen. Der Anker des Workout-Batches wird erst bestätigt, wenn alle Routenblöcke angekommen sind; nach einem Abbruch wird beim ersten fehlenden Block weitergemacht (die Workouts werden nicht erneut gesendet, die Route nicht erneut gelesen). Fortschritt und Zähler der Routen stehen unter `HKWorkoutRoute`. Routen werden nur an den eigenen Server gesendet und nie geloggt.
- **EKG**: Es werden nur Rohdaten übertragen (Einstufung unverändert, Spannungen). Die App interpretiert nichts und stellt keine Diagnose. Mehr als 40 000 Spannungswerte je EKG würden nicht abgeschnitten, sondern weggelassen.
- **Aktivitätsringe**: Der „Anker“ ist der letzte vollständig bestätigte Tag (`yyyy-MM-dd`, lokaler Kalendertag). Erster Lauf ab 2014-01-01 in 31-Tage-Blöcken (leere Blöcke werden übersprungen), danach ab Anker minus 7 Tage bis heute. Der heutige Tag wird mitgesendet, gilt aber erst am Folgetag als bestätigt. Der Server aktualisiert vorhandene Tage.
- `sync: "unsupported"` (Herzschlagserien, Audiogramme, Gemütszustand, Eigenschaften wie Geburtsdatum) wird weder angefragt noch übertragen und in der Berechtigungsübersicht als «in Version 1 nicht unterstützt» ausgewiesen. `local_only` (klinische Dokumente) bleibt auf dem Gerät.

## Bekannte Einschränkungen
- Nicht unterstützt in Version 1: Herzschlagserien, Audiogramme, Gemütszustand (State of Mind) und die Eigenschaften (Geburtsdatum, Geschlecht, Blutgruppe, Hauttyp, Rollstuhl). Klinische Daten bleiben lokal.
- Ändert sich ein bereits übertragenes Workout nachträglich, wird es nicht aktualisiert (der Server behält die erste Fassung je `hk_uuid`).
- Die Adapter sind nur gegen gefälschte Quellen getestet; echte HealthKit-Abfragen (Workouts, Routen, EKG, Ringe) sind auf einem Gerät mit Daten zu prüfen.
- Hintergrund-Synchronisation wird von iOS nicht garantiert (keine festen Intervalle).
- Jede Anmeldung registriert ein neues Gerät; Server-Anker eines früheren Geräts (`/sync/state`) sind daher nach Neuinstallation nicht auffindbar. Doppelte Daten verhindert der Server über `hk_uuid`.
- `HKCategoryTypeIdentifierEnvironmentalAudioExposureEvent` kennt das SDK nicht und wird als «nicht verfügbar» angezeigt.
