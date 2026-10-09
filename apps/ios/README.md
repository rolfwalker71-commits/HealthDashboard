# Health Sync (iOS)

Schlanke native App: **nur** HealthKit-Anbindung. Dashboards, Analysen und Benutzerverwaltung liegen in der Web-PWA.

## Aufbau
- `HealthDashboard.xcodeproj` – App-Target (SwiftUI, Swift 6, iOS 17+). Quellen in `HealthDashboard/` (synchronisierte Gruppe).
- `HealthSyncKit/` – lokales Swift-Package mit der gesamten testbaren Logik (Katalog, DTOs, `APIClient`, `KeychainStore`, `SyncStore`, `SyncEngine`, `HealthKitService`).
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
2. Bundle-ID ist `com.rolfwalker.HealthSync`; bei Bedarf anpassen. Dann auch die BGTask-Identifier in `Config/Info.plist` und `BackgroundScheduler.swift` (Präfix) angleichen.
3. Capabilities HealthKit (mit Background Delivery) und Background Modes sind in `HealthDashboard.entitlements` bzw. `Info.plist` vorbereitet.

## Funktionsweise der Synchronisation
Pro Datentyp: ausstehende Batch-Dateien senden, dann Seiten (2000) per `HKAnchoredObjectQueryDescriptor` lesen, jede Seite als Datei in Application Support sichern, hochladen und erst nach Serverantwort (auch `duplicate:true`) den Anker bestätigen. Zustand liegt komplett auf Platte. Abmelden mit anderem Konto/Server setzt den Zustand zurück.

## Bekannte Einschränkungen
- Adapter-Typen (Workouts, Routen, EKG, Herzschlagserien, Audiogramme, Aktivitätszusammenfassung, Gemütszustand, Eigenschaften) folgen in Phase 4; klinische Daten bleiben lokal.
- Hintergrund-Synchronisation wird von iOS nicht garantiert (keine festen Intervalle).
- Jede Anmeldung registriert ein neues Gerät; Server-Anker eines früheren Geräts (`/sync/state`) sind daher nach Neuinstallation nicht auffindbar. Doppelte Daten verhindert der Server über `hk_uuid`.
- `HKCategoryTypeIdentifierEnvironmentalAudioExposureEvent` kennt das SDK nicht und wird als «nicht verfügbar» angezeigt.
