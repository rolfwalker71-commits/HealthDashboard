#!/usr/bin/env python3
"""Erzeugt den versionierten HealthKit-Datenkatalog (catalog.json) und kopiert ihn an die Verbraucher.

Quelle der Wahrheit ist diese Tabelle. Identifikatoren sind die rohen HealthKit-Konstantenwerte
(z. B. "HKQuantityTypeIdentifierStepCount"). Die iOS-App löst sie zur Laufzeit auf; ist ein Typ im
installierten SDK/OS nicht vorhanden, wird er als «nicht unterstützt» ausgewiesen (nichts wird erfunden).

Aufruf: python3 packages/health-catalog/generate.py
"""
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
VERSION = 1
Q, C = "quantity", "category"

# (Bezeichner ohne Präfix, Art, Gruppe, Einheit, Aggregation, Name de, Name en)
# Aggregation: sum = kumulativ, avg = diskret (Durchschnitt/Min/Max), latest = zuletzt gültiger Wert, none
QUANTITY = [
    # Herz und Kreislauf
    ("HeartRate", "heart", "count/min", "avg", "Herzfrequenz", "Heart rate"),
    ("RestingHeartRate", "heart", "count/min", "avg", "Ruheherzfrequenz", "Resting heart rate"),
    ("HeartRateVariabilitySDNN", "heart", "ms", "avg", "Herzfrequenzvariabilität (SDNN)", "Heart rate variability (SDNN)"),
    ("WalkingHeartRateAverage", "heart", "count/min", "avg", "Durchschnittlicher Gehpuls", "Walking heart rate average"),
    ("HeartRateRecoveryOneMinute", "heart", "count/min", "avg", "Herzfrequenzerholung (1 Minute)", "Heart rate recovery (1 min)"),
    ("HeartRateVariabilityRMSSD", "heart", "ms", "avg", "Herzfrequenzvariabilität (RMSSD)", "Heart rate variability (RMSSD)"),
    ("VO2Max", "heart", "mL/kg/min", "avg", "VO₂max", "VO₂ max"),
    ("OxygenSaturation", "heart", "percent", "avg", "Sauerstoffsättigung", "Oxygen saturation"),
    ("BloodPressureSystolic", "heart", "mmHg", "avg", "Blutdruck systolisch", "Blood pressure systolic"),
    ("BloodPressureDiastolic", "heart", "mmHg", "avg", "Blutdruck diastolisch", "Blood pressure diastolic"),
    ("AtrialFibrillationBurden", "heart", "percent", "avg", "Vorhofflimmern-Anteil", "Atrial fibrillation burden"),
    ("PeripheralPerfusionIndex", "heart", "percent", "avg", "Periphere Perfusion", "Peripheral perfusion index"),
    # Atmung
    ("RespiratoryRate", "respiratory", "count/min", "avg", "Atemfrequenz", "Respiratory rate"),
    ("ForcedVitalCapacity", "respiratory", "L", "avg", "Forcierte Vitalkapazität", "Forced vital capacity"),
    ("ForcedExpiratoryVolume1", "respiratory", "L", "avg", "Einsekundenkapazität (FEV1)", "Forced expiratory volume (FEV1)"),
    ("PeakExpiratoryFlowRate", "respiratory", "L/min", "avg", "Spitzenfluss (PEF)", "Peak expiratory flow rate"),
    ("InhalerUsage", "respiratory", "count", "sum", "Inhalator-Anwendungen", "Inhaler usage"),
    # Aktivität
    ("StepCount", "activity", "count", "sum", "Schritte", "Steps"),
    ("DistanceWalkingRunning", "activity", "m", "sum", "Geh- und Laufdistanz", "Walking + running distance"),
    ("DistanceCycling", "activity", "m", "sum", "Raddistanz", "Cycling distance"),
    ("DistanceSwimming", "activity", "m", "sum", "Schwimmdistanz", "Swimming distance"),
    ("DistanceWheelchair", "activity", "m", "sum", "Rollstuhldistanz", "Wheelchair distance"),
    ("DistanceDownhillSnowSports", "activity", "m", "sum", "Distanz Ski/Snowboard", "Downhill snow sports distance"),
    ("PushCount", "activity", "count", "sum", "Rollstuhl-Stösse", "Wheelchair pushes"),
    ("SwimmingStrokeCount", "activity", "count", "sum", "Schwimmzüge", "Swimming stroke count"),
    ("FlightsClimbed", "activity", "count", "sum", "Stockwerke", "Flights climbed"),
    ("ActiveEnergyBurned", "activity", "kcal", "sum", "Aktive Energie", "Active energy"),
    ("BasalEnergyBurned", "activity", "kcal", "sum", "Ruheenergie", "Resting energy"),
    ("AppleExerciseTime", "activity", "min", "sum", "Trainingsminuten", "Exercise minutes"),
    ("AppleMoveTime", "activity", "min", "sum", "Bewegungsminuten", "Move minutes"),
    ("AppleStandTime", "activity", "min", "sum", "Stehminuten", "Stand minutes"),
    ("PhysicalEffort", "activity", "kcal/kg/hr", "avg", "Körperliche Anstrengung", "Physical effort"),
    ("TimeInDaylight", "activity", "min", "sum", "Zeit im Tageslicht", "Time in daylight"),
    ("CyclingSpeed", "activity", "m/s", "avg", "Radgeschwindigkeit", "Cycling speed"),
    ("CyclingPower", "activity", "W", "avg", "Radleistung", "Cycling power"),
    ("CyclingCadence", "activity", "count/min", "avg", "Trittfrequenz", "Cycling cadence"),
    ("CyclingFunctionalThresholdPower", "activity", "W", "latest", "Funktionelle Leistungsschwelle", "Cycling functional threshold power"),
    ("RunningSpeed", "activity", "m/s", "avg", "Laufgeschwindigkeit", "Running speed"),
    ("RunningPower", "activity", "W", "avg", "Laufleistung", "Running power"),
    ("RunningStrideLength", "activity", "m", "avg", "Laufschrittlänge", "Running stride length"),
    ("RunningVerticalOscillation", "activity", "cm", "avg", "Vertikale Oszillation", "Running vertical oscillation"),
    ("RunningGroundContactTime", "activity", "ms", "avg", "Bodenkontaktzeit", "Running ground contact time"),
    ("UnderwaterDepth", "activity", "m", "avg", "Tauchtiefe", "Underwater depth"),
    ("WaterTemperature", "activity", "degC", "avg", "Wassertemperatur", "Water temperature"),
    # Mobilität
    ("WalkingSpeed", "mobility", "m/s", "avg", "Gehgeschwindigkeit", "Walking speed"),
    ("WalkingStepLength", "mobility", "m", "avg", "Schrittlänge", "Walking step length"),
    ("WalkingAsymmetryPercentage", "mobility", "percent", "avg", "Gehasymmetrie", "Walking asymmetry"),
    ("WalkingDoubleSupportPercentage", "mobility", "percent", "avg", "Doppelte Stützphase", "Walking double support"),
    ("AppleWalkingSteadiness", "mobility", "percent", "avg", "Gehstabilität", "Walking steadiness"),
    ("StairAscentSpeed", "mobility", "m/s", "avg", "Treppensteiggeschwindigkeit", "Stair ascent speed"),
    ("StairDescentSpeed", "mobility", "m/s", "avg", "Treppenabstiegsgeschwindigkeit", "Stair descent speed"),
    ("SixMinuteWalkTestDistance", "mobility", "m", "latest", "6-Minuten-Gehtest", "Six-minute walk test distance"),
    ("NumberOfTimesFallen", "mobility", "count", "sum", "Anzahl Stürze", "Number of falls"),
    # Körper
    ("BodyMass", "body", "kg", "latest", "Körpergewicht", "Body mass"),
    ("Height", "body", "m", "latest", "Körpergrösse", "Height"),
    ("BodyMassIndex", "body", "count", "latest", "Body-Mass-Index", "Body mass index"),
    ("BodyFatPercentage", "body", "percent", "latest", "Körperfettanteil", "Body fat percentage"),
    ("LeanBodyMass", "body", "kg", "latest", "Fettfreie Körpermasse", "Lean body mass"),
    ("WaistCircumference", "body", "m", "latest", "Taillenumfang", "Waist circumference"),
    ("BodyTemperature", "body", "degC", "avg", "Körpertemperatur", "Body temperature"),
    ("BasalBodyTemperature", "body", "degC", "avg", "Basaltemperatur", "Basal body temperature"),
    ("AppleSleepingWristTemperature", "sleep", "degC", "avg", "Handgelenktemperatur im Schlaf", "Sleeping wrist temperature"),
    ("AppleSleepingBreathingDisturbances", "sleep", "count", "avg", "Atemstörungen im Schlaf", "Sleeping breathing disturbances"),
    # Weitere
    ("BloodGlucose", "other", "mg/dL", "avg", "Blutzucker", "Blood glucose"),
    ("InsulinDelivery", "other", "IU", "sum", "Insulinabgabe", "Insulin delivery"),
    ("BloodAlcoholContent", "other", "percent", "avg", "Blutalkohol", "Blood alcohol content"),
    ("NumberOfAlcoholicBeverages", "other", "count", "sum", "Alkoholische Getränke", "Alcoholic beverages"),
    ("ElectrodermalActivity", "other", "uS", "avg", "Elektrodermale Aktivität", "Electrodermal activity"),
    ("UVExposure", "other", "count", "sum", "UV-Belastung", "UV exposure"),
    # Gehör
    ("EnvironmentalAudioExposure", "audio", "dBASPL", "avg", "Umgebungslärm", "Environmental audio exposure"),
    ("HeadphoneAudioExposure", "audio", "dBASPL", "avg", "Kopfhörerlautstärke", "Headphone audio exposure"),
    ("EnvironmentalSoundReduction", "audio", "dBASPL", "avg", "Umgebungsgeräuschreduktion", "Environmental sound reduction"),
    # Ernährung
    ("DietaryEnergyConsumed", "nutrition", "kcal", "sum", "Energieaufnahme", "Dietary energy"),
    ("DietaryCarbohydrates", "nutrition", "g", "sum", "Kohlenhydrate", "Carbohydrates"),
    ("DietaryProtein", "nutrition", "g", "sum", "Eiweiss", "Protein"),
    ("DietaryFatTotal", "nutrition", "g", "sum", "Fett gesamt", "Total fat"),
    ("DietaryFatSaturated", "nutrition", "g", "sum", "Gesättigte Fette", "Saturated fat"),
    ("DietaryFatMonounsaturated", "nutrition", "g", "sum", "Einfach ungesättigte Fette", "Monounsaturated fat"),
    ("DietaryFatPolyunsaturated", "nutrition", "g", "sum", "Mehrfach ungesättigte Fette", "Polyunsaturated fat"),
    ("DietaryCholesterol", "nutrition", "mg", "sum", "Cholesterin", "Cholesterol"),
    ("DietarySodium", "nutrition", "mg", "sum", "Natrium", "Sodium"),
    ("DietaryFiber", "nutrition", "g", "sum", "Ballaststoffe", "Fiber"),
    ("DietarySugar", "nutrition", "g", "sum", "Zucker", "Sugar"),
    ("DietaryWater", "nutrition", "mL", "sum", "Wasseraufnahme", "Water"),
    ("DietaryCaffeine", "nutrition", "mg", "sum", "Koffein", "Caffeine"),
    ("DietaryCalcium", "nutrition", "mg", "sum", "Calcium", "Calcium"),
    ("DietaryIron", "nutrition", "mg", "sum", "Eisen", "Iron"),
    ("DietaryPotassium", "nutrition", "mg", "sum", "Kalium", "Potassium"),
    ("DietaryMagnesium", "nutrition", "mg", "sum", "Magnesium", "Magnesium"),
    ("DietaryZinc", "nutrition", "mg", "sum", "Zink", "Zinc"),
    ("DietaryVitaminA", "nutrition", "mcg", "sum", "Vitamin A", "Vitamin A"),
    ("DietaryVitaminB6", "nutrition", "mg", "sum", "Vitamin B6", "Vitamin B6"),
    ("DietaryVitaminB12", "nutrition", "mcg", "sum", "Vitamin B12", "Vitamin B12"),
    ("DietaryVitaminC", "nutrition", "mg", "sum", "Vitamin C", "Vitamin C"),
    ("DietaryVitaminD", "nutrition", "mcg", "sum", "Vitamin D", "Vitamin D"),
    ("DietaryVitaminE", "nutrition", "mg", "sum", "Vitamin E", "Vitamin E"),
    ("DietaryVitaminK", "nutrition", "mcg", "sum", "Vitamin K", "Vitamin K"),
    ("DietaryFolate", "nutrition", "mcg", "sum", "Folat", "Folate"),
    ("DietaryBiotin", "nutrition", "mcg", "sum", "Biotin", "Biotin"),
    ("DietaryChloride", "nutrition", "mg", "sum", "Chlorid", "Chloride"),
    ("DietaryChromium", "nutrition", "mcg", "sum", "Chrom", "Chromium"),
    ("DietaryCopper", "nutrition", "mg", "sum", "Kupfer", "Copper"),
    ("DietaryIodine", "nutrition", "mcg", "sum", "Jod", "Iodine"),
    ("DietaryManganese", "nutrition", "mg", "sum", "Mangan", "Manganese"),
    ("DietaryMolybdenum", "nutrition", "mcg", "sum", "Molybdän", "Molybdenum"),
    ("DietaryNiacin", "nutrition", "mg", "sum", "Niacin", "Niacin"),
    ("DietaryPantothenicAcid", "nutrition", "mg", "sum", "Pantothensäure", "Pantothenic acid"),
    ("DietaryPhosphorus", "nutrition", "mg", "sum", "Phosphor", "Phosphorus"),
    ("DietaryRiboflavin", "nutrition", "mg", "sum", "Riboflavin", "Riboflavin"),
    ("DietarySelenium", "nutrition", "mcg", "sum", "Selen", "Selenium"),
    ("DietaryThiamin", "nutrition", "mg", "sum", "Thiamin", "Thiamin"),
]

# (Bezeichner, Gruppe, Name de, Name en)
CATEGORY = [
    ("SleepAnalysis", "sleep", "Schlafanalyse", "Sleep analysis"),
    ("MindfulSession", "mindfulness", "Achtsamkeit", "Mindful session"),
    ("AppleStandHour", "activity", "Stehstunden", "Stand hours"),
    ("HighHeartRateEvent", "heart", "Hohe Herzfrequenz (Ereignis)", "High heart rate event"),
    ("LowHeartRateEvent", "heart", "Niedrige Herzfrequenz (Ereignis)", "Low heart rate event"),
    ("IrregularHeartRhythmEvent", "heart", "Unregelmässiger Rhythmus (Ereignis)", "Irregular heart rhythm event"),
    ("LowCardioFitnessEvent", "heart", "Niedrige Fitness (Ereignis)", "Low cardio fitness event"),
    ("EnvironmentalAudioExposureEvent", "audio", "Umgebungslärm (Ereignis)", "Environmental audio exposure event"),
    ("HeadphoneAudioExposureEvent", "audio", "Kopfhörerlautstärke (Ereignis)", "Headphone audio exposure event"),
    ("HandwashingEvent", "other", "Händewaschen", "Handwashing"),
    ("ToothbrushingEvent", "other", "Zähneputzen", "Toothbrushing"),
    ("SexualActivity", "reproductive", "Sexuelle Aktivität", "Sexual activity"),
    ("MenstrualFlow", "reproductive", "Menstruationsblutung", "Menstrual flow"),
    ("IntermenstrualBleeding", "reproductive", "Zwischenblutung", "Intermenstrual bleeding"),
    ("CervicalMucusQuality", "reproductive", "Zervixschleim", "Cervical mucus quality"),
    ("OvulationTestResult", "reproductive", "Ovulationstest", "Ovulation test result"),
    ("PregnancyTestResult", "reproductive", "Schwangerschaftstest", "Pregnancy test result"),
    ("ProgesteroneTestResult", "reproductive", "Progesterontest", "Progesterone test result"),
    ("Contraceptive", "reproductive", "Verhütung", "Contraceptive"),
    ("Lactation", "reproductive", "Stillzeit", "Lactation"),
    ("Pregnancy", "reproductive", "Schwangerschaft", "Pregnancy"),
    ("InfrequentMenstrualCycles", "reproductive", "Seltene Zyklen", "Infrequent menstrual cycles"),
    ("IrregularMenstrualCycles", "reproductive", "Unregelmässige Zyklen", "Irregular menstrual cycles"),
    ("PersistentIntermenstrualBleeding", "reproductive", "Anhaltende Zwischenblutung", "Persistent intermenstrual bleeding"),
    ("ProlongedMenstrualPeriods", "reproductive", "Verlängerte Periode", "Prolonged menstrual periods"),
]
SYMPTOMS = [
    ("AbdominalCramps", "Bauchkrämpfe", "Abdominal cramps"), ("Acne", "Akne", "Acne"),
    ("AppetiteChanges", "Appetitveränderungen", "Appetite changes"), ("BladderIncontinence", "Blasenschwäche", "Bladder incontinence"),
    ("Bloating", "Blähungen", "Bloating"), ("BreastPain", "Brustschmerzen", "Breast pain"),
    ("ChestTightnessOrPain", "Brustenge oder -schmerzen", "Chest tightness or pain"), ("Chills", "Schüttelfrost", "Chills"),
    ("Constipation", "Verstopfung", "Constipation"), ("Coughing", "Husten", "Coughing"), ("Diarrhea", "Durchfall", "Diarrhea"),
    ("Dizziness", "Schwindel", "Dizziness"), ("DrySkin", "Trockene Haut", "Dry skin"), ("Fainting", "Ohnmacht", "Fainting"),
    ("Fatigue", "Müdigkeit", "Fatigue"), ("Fever", "Fieber", "Fever"), ("GeneralizedBodyAche", "Gliederschmerzen", "Generalized body ache"),
    ("HairLoss", "Haarausfall", "Hair loss"), ("Headache", "Kopfschmerzen", "Headache"), ("Heartburn", "Sodbrennen", "Heartburn"),
    ("HotFlashes", "Hitzewallungen", "Hot flashes"), ("LossOfSmell", "Geruchsverlust", "Loss of smell"),
    ("LossOfTaste", "Geschmacksverlust", "Loss of taste"), ("LowerBackPain", "Rückenschmerzen unten", "Lower back pain"),
    ("MemoryLapse", "Gedächtnislücken", "Memory lapse"), ("MoodChanges", "Stimmungsschwankungen", "Mood changes"),
    ("Nausea", "Übelkeit", "Nausea"), ("NightSweats", "Nachtschweiss", "Night sweats"), ("PelvicPain", "Beckenschmerzen", "Pelvic pain"),
    ("RapidPoundingOrFlutteringHeartbeat", "Herzrasen oder -flattern", "Rapid, pounding, or fluttering heartbeat"),
    ("RunnyNose", "Laufende Nase", "Runny nose"), ("ShortnessOfBreath", "Kurzatmigkeit", "Shortness of breath"),
    ("SinusCongestion", "Verstopfte Nase", "Sinus congestion"), ("SkippedHeartbeat", "Herzaussetzer", "Skipped heartbeat"),
    ("SleepChanges", "Schlafveränderungen", "Sleep changes"), ("SoreThroat", "Halsschmerzen", "Sore throat"),
    ("VaginalDryness", "Vaginale Trockenheit", "Vaginal dryness"), ("Vomiting", "Erbrechen", "Vomiting"), ("Wheezing", "Pfeifende Atmung", "Wheezing"),
]
# Spezialtypen: (Identifikator, Art, Gruppe, Richtlinie, Name de, Name en, Hinweis)
SPECIAL = [
    ("HKWorkoutType", "workout", "workout", "adapter", "Workouts", "Workouts", "Workout-Adapter: Workouts mit Statistiken"),
    ("HKWorkoutRoute", "route", "workout", "adapter", "GPS-Routen", "GPS routes", "Routen-Adapter; besonders sensibel, nie automatisch freigegeben"),
    ("HKElectrocardiogramType", "ecg", "heart", "adapter", "EKG", "Electrocardiograms", "EKG-Adapter inkl. Spannungsverlauf; sensibel, keine Diagnose"),
    ("HKActivitySummaryType", "activity_summary", "activity", "adapter", "Aktivitätsringe (Tageszusammenfassung)", "Activity summaries", "Tageszusammenfassung der Ringe"),
    ("HKDataTypeIdentifierHeartbeatSeries", "series", "heart", "unsupported", "Herzschlagserien", "Heartbeat series", "In Version 1 nicht unterstützt; bleibt in Apple Health"),
    ("HKAudiogramSampleType", "audiogram", "audio", "unsupported", "Audiogramme", "Audiograms", "In Version 1 nicht unterstützt; bleibt in Apple Health"),
    ("HKStateOfMindType", "state_of_mind", "mindfulness", "unsupported", "Gemütszustand", "State of mind", "In Version 1 nicht unterstützt; sensibel, bleibt in Apple Health"),
    ("HKClinicalTypeIdentifierAllergyRecord", "clinical", "clinical", "local_only", "Klinische Daten: Allergien", "Clinical: allergies", "Bleibt lokal; Übertragung nur nach rechtlicher Prüfung"),
    ("HKClinicalTypeIdentifierConditionRecord", "clinical", "clinical", "local_only", "Klinische Daten: Diagnosen", "Clinical: conditions", "Bleibt lokal"),
    ("HKClinicalTypeIdentifierImmunizationRecord", "clinical", "clinical", "local_only", "Klinische Daten: Impfungen", "Clinical: immunizations", "Bleibt lokal"),
    ("HKClinicalTypeIdentifierLabResultRecord", "clinical", "clinical", "local_only", "Klinische Daten: Laborwerte", "Clinical: lab results", "Bleibt lokal"),
    ("HKClinicalTypeIdentifierMedicationRecord", "clinical", "clinical", "local_only", "Klinische Daten: Medikamente", "Clinical: medications", "Bleibt lokal"),
    ("HKClinicalTypeIdentifierProcedureRecord", "clinical", "clinical", "local_only", "Klinische Daten: Eingriffe", "Clinical: procedures", "Bleibt lokal"),
    ("HKClinicalTypeIdentifierVitalSignRecord", "clinical", "clinical", "local_only", "Klinische Daten: Vitalwerte", "Clinical: vital signs", "Bleibt lokal"),
    ("HKCharacteristicTypeIdentifierDateOfBirth", "characteristic", "profile", "unsupported", "Geburtsdatum", "Date of birth", "Eigenschaft; wird nicht übertragen"),
    ("HKCharacteristicTypeIdentifierBiologicalSex", "characteristic", "profile", "unsupported", "Biologisches Geschlecht", "Biological sex", "Eigenschaft; wird nicht übertragen"),
    ("HKCharacteristicTypeIdentifierBloodType", "characteristic", "profile", "unsupported", "Blutgruppe", "Blood type", "Eigenschaft; wird nicht übertragen"),
    ("HKCharacteristicTypeIdentifierFitzpatrickSkinType", "characteristic", "profile", "unsupported", "Hauttyp", "Skin type", "Eigenschaft; wird nicht übertragen"),
    ("HKCharacteristicTypeIdentifierWheelchairUse", "characteristic", "profile", "unsupported", "Rollstuhlnutzung", "Wheelchair use", "Eigenschaft; wird nicht übertragen"),
]
# Android (Health Connect) liefert diese Typen; alle übrigen gibt es nur auf Apple. Die interne Kennung bleibt die
# HealthKit-Kennung, die Android-App rechnet Werte in die hier angegebene Einheit um.
HEALTH_CONNECT = {
    *(f"HKQuantityTypeIdentifier{n}" for n in (
        "HeartRate", "RestingHeartRate", "HeartRateVariabilityRMSSD", "VO2Max", "OxygenSaturation",
        "BloodPressureSystolic", "BloodPressureDiastolic", "RespiratoryRate", "StepCount", "DistanceWalkingRunning",
        "FlightsClimbed", "ActiveEnergyBurned", "PushCount", "BodyMass", "Height", "BodyFatPercentage", "LeanBodyMass",
        "BodyTemperature", "BasalBodyTemperature", "BloodGlucose", "DietaryWater", "DietaryEnergyConsumed",
        "DietaryCarbohydrates", "DietaryProtein", "DietaryFatTotal", "DietaryFatSaturated", "DietaryFiber",
        "DietarySugar", "DietarySodium", "DietaryCaffeine")),
    "HKCategoryTypeIdentifierSleepAnalysis", "HKWorkoutType", "HKWorkoutRoute",
}
ANDROID_ONLY = {"HKQuantityTypeIdentifierHeartRateVariabilityRMSSD"}
SENSITIVE_GROUPS = {"reproductive", "symptoms", "clinical", "mindfulness"}


def build():
    types = []
    for ident, group, unit, agg, de, en in QUANTITY:
        types.append(dict(id=f"HKQuantityTypeIdentifier{ident}", kind=Q, group=group, unit=unit, aggregation=agg,
                          sync="sync", sensitive=group in SENSITIVE_GROUPS, name={"de": de, "en": en}))
    for ident, group, de, en in CATEGORY:
        types.append(dict(id=f"HKCategoryTypeIdentifier{ident}", kind=C, group=group, unit=None,
                          aggregation="none", sync="sync", sensitive=group in SENSITIVE_GROUPS, name={"de": de, "en": en}))
    for ident, de, en in SYMPTOMS:
        types.append(dict(id=f"HKCategoryTypeIdentifier{ident}", kind=C, group="symptoms", unit=None,
                          aggregation="none", sync="sync", sensitive=True, name={"de": de, "en": en}))
    for ident, kind, group, sync, de, en, note in SPECIAL:
        types.append(dict(id=ident, kind=kind, group=group, unit=None, aggregation="none", sync=sync,
                          sensitive=group in SENSITIVE_GROUPS or kind in ("route", "ecg"), name={"de": de, "en": en}, note=note))
    ids = [t["id"] for t in types]
    assert HEALTH_CONNECT <= set(ids), HEALTH_CONNECT - set(ids)
    for t in types:
        t["platforms"] = ([] if t["id"] in ANDROID_ONLY else ["apple_health"]) + (["health_connect"] if t["id"] in HEALTH_CONNECT else [])
    assert len(ids) == len(set(ids)), "doppelte Identifikatoren"
    return {
        "version": VERSION,
        "note": "Einheit 'percent': HealthKit liefert Anteile (0..1). Schlaf-Kategoriewerte: 0 imBett, 1 schläft (unspezifisch), 2 wach, 3 Kernschlaf, 4 Tiefschlaf, 5 REM.",
        "units": sorted({t["unit"] for t in types if t["unit"]}),
        "types": types,
    }


def main():
    text = json.dumps(build(), ensure_ascii=False, indent=1) + "\n"
    targets = [
        ROOT / "packages/health-catalog/catalog.json",
        ROOT / "services/api/health_api/data/catalog.json",
        ROOT / "apps/ios/HealthSyncKit/Sources/HealthSyncKit/Resources/catalog.json",
        ROOT / "apps/android/app/src/main/assets/catalog.json",
    ]
    check = "--check" in sys.argv
    for t in targets:
        if check:
            if not t.exists() or t.read_text() != text:
                print(f"VERALTET: {t.relative_to(ROOT)}")
                sys.exit(1)
        else:
            t.parent.mkdir(parents=True, exist_ok=True)
            t.write_text(text)
    print(("Katalog aktuell" if check else "Katalog geschrieben"), "-", len(build()["types"]), "Typen")


if __name__ == "__main__":
    main()
