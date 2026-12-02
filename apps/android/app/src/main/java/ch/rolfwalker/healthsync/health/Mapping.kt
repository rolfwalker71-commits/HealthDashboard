package ch.rolfwalker.healthsync.health

import androidx.health.connect.client.records.*
import androidx.health.connect.client.records.metadata.Device
import ch.rolfwalker.healthsync.core.Sample
import java.time.Instant
import java.util.UUID
import kotlin.reflect.KClass

/**
 * Übersetzt Health-Connect-Records in die Typen und Einheiten des Servers (packages/health-catalog/generate.py).
 * Die Typnamen sind die HealthKit-Kennungen. Anteile werden wie bei Apple als 0..1 übertragen.
 */
data class Value(val type: String, val start: Instant, val end: Instant, val value: Double? = null, val unit: String? = null, val category: Int? = null)

class RecordSpec<T : Record>(val key: String, val record: KClass<T>, val types: List<String>, val values: (T) -> List<Value>) {
    @Suppress("UNCHECKED_CAST")
    fun valuesOf(r: Record): List<Value> = values(r as T)
}

private const val Q = "HKQuantityTypeIdentifier"
const val SLEEP = "HKCategoryTypeIdentifierSleepAnalysis"

private inline fun <reified T : Record> single(name: String, unit: String, crossinline at: (T) -> Pair<Instant, Instant>, crossinline value: (T) -> Double) =
    RecordSpec(name, T::class, listOf("$Q$name")) { r: T ->
        val (a, b) = at(r)
        listOf(Value("$Q$name", a, b, value(r), unit))
    }

/** Schlafphasen: Werte wie HealthKit (0 im Bett, 1 schläft, 2 wach, 3 Kern, 4 Tief, 5 REM). */
fun sleepStage(stage: Int): Int? = when (stage) {
    SleepSessionRecord.STAGE_TYPE_AWAKE, SleepSessionRecord.STAGE_TYPE_AWAKE_IN_BED -> 2
    SleepSessionRecord.STAGE_TYPE_LIGHT -> 3
    SleepSessionRecord.STAGE_TYPE_DEEP -> 4
    SleepSessionRecord.STAGE_TYPE_REM -> 5
    SleepSessionRecord.STAGE_TYPE_OUT_OF_BED -> null
    else -> 1
}

private val NUTRIENTS: List<Triple<String, String, (NutritionRecord) -> Double?>> = listOf(
    Triple("DietaryEnergyConsumed", "kcal") { it.energy?.inKilocalories },
    Triple("DietaryCarbohydrates", "g") { it.totalCarbohydrate?.inGrams },
    Triple("DietaryProtein", "g") { it.protein?.inGrams },
    Triple("DietaryFatTotal", "g") { it.totalFat?.inGrams },
    Triple("DietaryFatSaturated", "g") { it.saturatedFat?.inGrams },
    Triple("DietaryFiber", "g") { it.dietaryFiber?.inGrams },
    Triple("DietarySugar", "g") { it.sugar?.inGrams },
    Triple("DietarySodium", "mg") { it.sodium?.inGrams?.times(1000) },
    Triple("DietaryCaffeine", "mg") { it.caffeine?.inGrams?.times(1000) },
)

val RECORD_SPECS: List<RecordSpec<*>> = listOf(
    single<StepsRecord>("StepCount", "count", { it.startTime to it.endTime }) { it.count.toDouble() },
    single<DistanceRecord>("DistanceWalkingRunning", "m", { it.startTime to it.endTime }) { it.distance.inMeters },
    single<FloorsClimbedRecord>("FlightsClimbed", "count", { it.startTime to it.endTime }) { it.floors },
    single<ActiveCaloriesBurnedRecord>("ActiveEnergyBurned", "kcal", { it.startTime to it.endTime }) { it.energy.inKilocalories },
    single<WheelchairPushesRecord>("PushCount", "count", { it.startTime to it.endTime }) { it.count.toDouble() },
    RecordSpec("HeartRate", HeartRateRecord::class, listOf("${Q}HeartRate")) { r ->
        r.samples.map { Value("${Q}HeartRate", it.time, it.time, it.beatsPerMinute.toDouble(), "count/min") }
    },
    single<RestingHeartRateRecord>("RestingHeartRate", "count/min", { it.time to it.time }) { it.beatsPerMinute.toDouble() },
    single<HeartRateVariabilityRmssdRecord>("HeartRateVariabilityRMSSD", "ms", { it.time to it.time }) { it.heartRateVariabilityMillis },
    single<Vo2MaxRecord>("VO2Max", "mL/kg/min", { it.time to it.time }) { it.vo2MillilitersPerMinuteKilogram },
    single<OxygenSaturationRecord>("OxygenSaturation", "percent", { it.time to it.time }) { it.percentage.value / 100 },
    RecordSpec("BloodPressure", BloodPressureRecord::class, listOf("${Q}BloodPressureSystolic", "${Q}BloodPressureDiastolic")) { r ->
        listOf(
            Value("${Q}BloodPressureSystolic", r.time, r.time, r.systolic.inMillimetersOfMercury, "mmHg"),
            Value("${Q}BloodPressureDiastolic", r.time, r.time, r.diastolic.inMillimetersOfMercury, "mmHg"),
        )
    },
    single<RespiratoryRateRecord>("RespiratoryRate", "count/min", { it.time to it.time }) { it.rate },
    single<BodyTemperatureRecord>("BodyTemperature", "degC", { it.time to it.time }) { it.temperature.inCelsius },
    single<BasalBodyTemperatureRecord>("BasalBodyTemperature", "degC", { it.time to it.time }) { it.temperature.inCelsius },
    single<BloodGlucoseRecord>("BloodGlucose", "mg/dL", { it.time to it.time }) { it.level.inMilligramsPerDeciliter },
    single<WeightRecord>("BodyMass", "kg", { it.time to it.time }) { it.weight.inKilograms },
    single<HeightRecord>("Height", "m", { it.time to it.time }) { it.height.inMeters },
    single<BodyFatRecord>("BodyFatPercentage", "percent", { it.time to it.time }) { it.percentage.value / 100 },
    single<LeanBodyMassRecord>("LeanBodyMass", "kg", { it.time to it.time }) { it.mass.inKilograms },
    single<HydrationRecord>("DietaryWater", "mL", { it.startTime to it.endTime }) { it.volume.inMilliliters },
    RecordSpec("Nutrition", NutritionRecord::class, NUTRIENTS.map { "$Q${it.first}" }) { r ->
        NUTRIENTS.mapNotNull { (name, unit, read) -> read(r)?.let { Value("$Q$name", r.startTime, r.endTime, it, unit) } }
    },
    RecordSpec("Sleep", SleepSessionRecord::class, listOf(SLEEP)) { r ->
        // Die Sitzung zählt als «im Bett»; ohne Phasen zusätzlich als «schläft».
        buildList {
            add(Value(SLEEP, r.startTime, r.endTime, category = 0))
            if (r.stages.isEmpty()) add(Value(SLEEP, r.startTime, r.endTime, category = 1))
            r.stages.forEach { s -> sleepStage(s.stage)?.let { add(Value(SLEEP, s.startTime, s.endTime, category = it)) } }
        }
    },
)

private val KNOWN_APPS = mapOf(
    "com.sec.android.app.shealth" to "Samsung Health",
    "com.fitbit.FitbitMobile" to "Fitbit",
    "com.google.android.apps.fitness" to "Google Fit",
    "com.google.android.apps.healthdata" to "Health Connect",
    "com.garmin.android.apps.connectmobile" to "Garmin Connect",
    "com.withings.wiscale2" to "Withings",
)

/** Name der App, die den Record geschrieben hat; `label` liefert den installierten Namen, wenn sichtbar. */
fun sourceName(packageName: String, label: (String) -> String?): String = label(packageName) ?: KNOWN_APPS[packageName] ?: packageName

/** «Watch …» im Gerätenamen: Der Server bevorzugt bei Summen die Uhr, damit Telefon und Uhr nicht doppelt zählen. */
fun deviceName(device: Device?): String? {
    if (device == null) return null
    val name = listOfNotNull(device.manufacturer, device.model).joinToString(" ")
    return (if (device.type == Device.TYPE_WATCH) "Watch $name".trim() else name).ifBlank { null }
}

/** Stabile Kennung je Record, Typ und Position, damit wiederholtes Senden nichts verdoppelt. */
fun stableUuid(recordId: String, type: String, index: Int): String =
    UUID.nameUUIDFromBytes("$recordId|$type|$index".toByteArray()).toString()

fun samplesOf(spec: RecordSpec<*>, record: Record, label: (String) -> String?): List<Pair<String, Sample>> {
    val meta = record.metadata
    val index = HashMap<String, Int>()
    return spec.valuesOf(record).map { v ->
        val i = index.getOrDefault(v.type, 0).also { index[v.type] = it + 1 }
        v.type to Sample(
            uuid = stableUuid(meta.id, v.type, i), start = v.start.toString(), end = v.end.toString(), value = v.value,
            unit = v.unit, categoryValue = v.category, sourceName = sourceName(meta.dataOrigin.packageName, label).take(120),
            sourceBundle = meta.dataOrigin.packageName.take(160), sourceDevice = deviceName(meta.device)?.take(120), recordId = meta.id,
        )
    }
}

/** Sportart als Nummer und Name wie bei HealthKit, damit Web und Berichte beide gleich behandeln. */
fun sportOf(exerciseType: Int): Pair<Int, String> = when (exerciseType) {
    ExerciseSessionRecord.EXERCISE_TYPE_RUNNING, ExerciseSessionRecord.EXERCISE_TYPE_RUNNING_TREADMILL -> 37 to "running"
    ExerciseSessionRecord.EXERCISE_TYPE_BIKING, ExerciseSessionRecord.EXERCISE_TYPE_BIKING_STATIONARY -> 13 to "cycling"
    ExerciseSessionRecord.EXERCISE_TYPE_WALKING -> 52 to "walking"
    ExerciseSessionRecord.EXERCISE_TYPE_HIKING -> 24 to "hiking"
    ExerciseSessionRecord.EXERCISE_TYPE_SWIMMING_OPEN_WATER, ExerciseSessionRecord.EXERCISE_TYPE_SWIMMING_POOL -> 46 to "swimming"
    ExerciseSessionRecord.EXERCISE_TYPE_STRENGTH_TRAINING, ExerciseSessionRecord.EXERCISE_TYPE_WEIGHTLIFTING -> 50 to "traditionalStrengthTraining"
    ExerciseSessionRecord.EXERCISE_TYPE_HIGH_INTENSITY_INTERVAL_TRAINING -> 63 to "highIntensityIntervalTraining"
    ExerciseSessionRecord.EXERCISE_TYPE_ROWING, ExerciseSessionRecord.EXERCISE_TYPE_ROWING_MACHINE -> 35 to "rowing"
    ExerciseSessionRecord.EXERCISE_TYPE_YOGA -> 57 to "yoga"
    ExerciseSessionRecord.EXERCISE_TYPE_SKIING -> 61 to "downhillSkiing"
    else -> 3000 to "other"
}
