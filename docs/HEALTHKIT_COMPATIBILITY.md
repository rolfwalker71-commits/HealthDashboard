# HealthKit-Kompatibilitäts- und Berechtigungsmatrix

Katalogversion 1 · 194 Datentypen. Erzeugt mit `python3 packages/health-catalog/matrix.py` aus `packages/health-catalog/catalog.json`; nicht von Hand ändern.

Die Identifikatoren sind die rohen HealthKit-Konstanten. Die App löst sie zur Laufzeit auf; ist ein Typ im installierten SDK oder auf dem Gerät nicht vorhanden, wird er als «nicht verfügbar» ausgewiesen. Es werden keine Typen erfunden.

HealthKit verrät einen verweigerten *Lesezugriff* nicht. Die App behauptet deshalb nie einen Berechtigungsstatus, sondern zeigt nur «Anfrage gestellt» und «Daten gefunden».

## Übertragungsart

| Art | Anzahl | Bedeutung |
|---|---|---|
| `sync` | 175 | Wird als Einzelmesswert importiert und synchronisiert. |
| `adapter` | 4 | Wird über einen spezialisierten Adapter importiert (eigener Datenaufbau). |
| `unsupported` | 8 | In Version 1 nicht unterstützt. Bleibt in Apple Health; wird nicht angefragt oder übertragen. |
| `local_only` | 7 | Klinische Daten: bleiben ausschliesslich lokal auf dem Gerät. Nicht angefragt, nicht übertragen, nie an KI. |

## Besonders sensible Daten

Als `sensitive` markiert sind Zyklus/Fortpflanzung, Symptome, klinische Daten, Achtsamkeit, GPS-Routen und EKG. Sie werden nie automatisch mit der Familie geteilt und nie ungeprüft an externe KI-Dienste gesendet.

## Typen mit Art `adapter`

| Typ | Name (de) | Hinweis |
|---|---|---|
| `HKWorkoutType` | Workouts | Workout-Adapter: Workouts mit Statistiken |
| `HKWorkoutRoute` | GPS-Routen | Routen-Adapter; besonders sensibel, nie automatisch freigegeben |
| `HKElectrocardiogramType` | EKG | EKG-Adapter inkl. Spannungsverlauf; sensibel, keine Diagnose |
| `HKActivitySummaryType` | Aktivitätsringe (Tageszusammenfassung) | Tageszusammenfassung der Ringe |

## Typen mit Art `unsupported`

| Typ | Name (de) | Hinweis |
|---|---|---|
| `HKDataTypeIdentifierHeartbeatSeries` | Herzschlagserien | In Version 1 nicht unterstützt; bleibt in Apple Health |
| `HKAudiogramSampleType` | Audiogramme | In Version 1 nicht unterstützt; bleibt in Apple Health |
| `HKStateOfMindType` | Gemütszustand | In Version 1 nicht unterstützt; sensibel, bleibt in Apple Health |
| `HKCharacteristicTypeIdentifierDateOfBirth` | Geburtsdatum | Eigenschaft; wird nicht übertragen |
| `HKCharacteristicTypeIdentifierBiologicalSex` | Biologisches Geschlecht | Eigenschaft; wird nicht übertragen |
| `HKCharacteristicTypeIdentifierBloodType` | Blutgruppe | Eigenschaft; wird nicht übertragen |
| `HKCharacteristicTypeIdentifierFitzpatrickSkinType` | Hauttyp | Eigenschaft; wird nicht übertragen |
| `HKCharacteristicTypeIdentifierWheelchairUse` | Rollstuhlnutzung | Eigenschaft; wird nicht übertragen |

## Typen mit Art `local_only`

| Typ | Name (de) | Hinweis |
|---|---|---|
| `HKClinicalTypeIdentifierAllergyRecord` | Klinische Daten: Allergien | Bleibt lokal; Übertragung nur nach rechtlicher Prüfung |
| `HKClinicalTypeIdentifierConditionRecord` | Klinische Daten: Diagnosen | Bleibt lokal |
| `HKClinicalTypeIdentifierImmunizationRecord` | Klinische Daten: Impfungen | Bleibt lokal |
| `HKClinicalTypeIdentifierLabResultRecord` | Klinische Daten: Laborwerte | Bleibt lokal |
| `HKClinicalTypeIdentifierMedicationRecord` | Klinische Daten: Medikamente | Bleibt lokal |
| `HKClinicalTypeIdentifierProcedureRecord` | Klinische Daten: Eingriffe | Bleibt lokal |
| `HKClinicalTypeIdentifierVitalSignRecord` | Klinische Daten: Vitalwerte | Bleibt lokal |

## Typen mit Art `sync` nach Gruppe

| Gruppe | Anzahl | sensibel |
|---|---|---|
| activity | 28 | nein |
| audio | 5 | nein |
| body | 8 | nein |
| heart | 16 | nein |
| mindfulness | 1 | ja |
| mobility | 9 | nein |
| nutrition | 39 | nein |
| other | 8 | nein |
| reproductive | 14 | ja |
| respiratory | 5 | nein |
| sleep | 3 | nein |
| symptoms | 39 | ja |

## Android (Health Connect)

Diese Typen liefert auch bzw. nur die Android-App; alle übrigen gibt es nur auf Apple.

| Typ | Name (de) | nur Android |
|---|---|---|
| `HKQuantityTypeIdentifierHeartRate` | Herzfrequenz |  |
| `HKQuantityTypeIdentifierRestingHeartRate` | Ruheherzfrequenz |  |
| `HKQuantityTypeIdentifierHeartRateVariabilityRMSSD` | Herzfrequenzvariabilität (RMSSD) | ja |
| `HKQuantityTypeIdentifierVO2Max` | VO₂max |  |
| `HKQuantityTypeIdentifierOxygenSaturation` | Sauerstoffsättigung |  |
| `HKQuantityTypeIdentifierBloodPressureSystolic` | Blutdruck systolisch |  |
| `HKQuantityTypeIdentifierBloodPressureDiastolic` | Blutdruck diastolisch |  |
| `HKQuantityTypeIdentifierRespiratoryRate` | Atemfrequenz |  |
| `HKQuantityTypeIdentifierStepCount` | Schritte |  |
| `HKQuantityTypeIdentifierDistanceWalkingRunning` | Geh- und Laufdistanz |  |
| `HKQuantityTypeIdentifierPushCount` | Rollstuhl-Stösse |  |
| `HKQuantityTypeIdentifierFlightsClimbed` | Stockwerke |  |
| `HKQuantityTypeIdentifierActiveEnergyBurned` | Aktive Energie |  |
| `HKQuantityTypeIdentifierBodyMass` | Körpergewicht |  |
| `HKQuantityTypeIdentifierHeight` | Körpergrösse |  |
| `HKQuantityTypeIdentifierBodyFatPercentage` | Körperfettanteil |  |
| `HKQuantityTypeIdentifierLeanBodyMass` | Fettfreie Körpermasse |  |
| `HKQuantityTypeIdentifierBodyTemperature` | Körpertemperatur |  |
| `HKQuantityTypeIdentifierBasalBodyTemperature` | Basaltemperatur |  |
| `HKQuantityTypeIdentifierBloodGlucose` | Blutzucker |  |
| `HKQuantityTypeIdentifierDietaryEnergyConsumed` | Energieaufnahme |  |
| `HKQuantityTypeIdentifierDietaryCarbohydrates` | Kohlenhydrate |  |
| `HKQuantityTypeIdentifierDietaryProtein` | Eiweiss |  |
| `HKQuantityTypeIdentifierDietaryFatTotal` | Fett gesamt |  |
| `HKQuantityTypeIdentifierDietaryFatSaturated` | Gesättigte Fette |  |
| `HKQuantityTypeIdentifierDietarySodium` | Natrium |  |
| `HKQuantityTypeIdentifierDietaryFiber` | Ballaststoffe |  |
| `HKQuantityTypeIdentifierDietarySugar` | Zucker |  |
| `HKQuantityTypeIdentifierDietaryWater` | Wasseraufnahme |  |
| `HKQuantityTypeIdentifierDietaryCaffeine` | Koffein |  |
| `HKCategoryTypeIdentifierSleepAnalysis` | Schlafanalyse |  |
| `HKWorkoutType` | Workouts |  |
| `HKWorkoutRoute` | GPS-Routen |  |
