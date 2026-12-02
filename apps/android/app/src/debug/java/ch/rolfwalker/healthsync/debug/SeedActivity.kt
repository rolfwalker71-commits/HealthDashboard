package ch.rolfwalker.healthsync.debug

import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.result.contract.ActivityResultContracts
import androidx.health.connect.client.HealthConnectClient
import androidx.health.connect.client.PermissionController
import androidx.health.connect.client.permission.HealthPermission
import androidx.health.connect.client.records.*
import androidx.health.connect.client.records.metadata.Device
import androidx.health.connect.client.records.metadata.Metadata
import androidx.health.connect.client.units.Length
import androidx.health.connect.client.units.Mass
import androidx.lifecycle.lifecycleScope
import kotlinx.coroutines.launch
import java.time.Duration
import java.time.LocalDate
import java.time.ZoneId

/** Nur Debug: schreibt synthetische Werte der letzten 7 Tage, damit die Synchronisation im Emulator prüfbar ist. */
class SeedActivity : ComponentActivity() {
    private val permissions = setOf(StepsRecord::class, HeartRateRecord::class, SleepSessionRecord::class, ExerciseSessionRecord::class,
        WeightRecord::class, DistanceRecord::class).map { HealthPermission.getWritePermission(it) }.toSet()

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        registerForActivityResult(PermissionController.createRequestPermissionResultContract()) { granted ->
            if (granted.containsAll(permissions)) lifecycleScope.launch { seed(); finish() } else finish()
        }.launch(permissions)
    }

    private suspend fun seed() {
        val zone = ZoneId.systemDefault()
        val watch = Device(type = Device.TYPE_WATCH, manufacturer = "Google", model = "Pixel Watch")
        fun meta(id: String) = Metadata.autoRecorded(clientRecordId = id, device = watch)
        val records = mutableListOf<Record>()
        for (back in 1L..7L) {
            val day = LocalDate.now().minusDays(back)
            val offset = zone.rules.getOffset(day.atTime(12, 0))
            fun at(h: Int, m: Int = 0) = day.atTime(h, m).toInstant(offset)
            records += StepsRecord(at(9), offset, at(10), offset, 4000 + back * 350, meta("steps-$day"))
            records += HeartRateRecord(at(11), offset, at(11, 3), offset,
                (0..2).map { HeartRateRecord.Sample(at(11, it), 62 + back + it) }, meta("hr-$day"))
            records += WeightRecord(at(7), offset, Mass.kilograms(72.0 + back * 0.1), meta("weight-$day"))
            val bed = at(1)
            records += SleepSessionRecord(bed, offset, at(7), offset, meta("sleep-$day"), stages = listOf(
                SleepSessionRecord.Stage(bed, bed + Duration.ofHours(2), SleepSessionRecord.STAGE_TYPE_LIGHT),
                SleepSessionRecord.Stage(bed + Duration.ofHours(2), bed + Duration.ofHours(4), SleepSessionRecord.STAGE_TYPE_DEEP),
                SleepSessionRecord.Stage(bed + Duration.ofHours(4), at(7), SleepSessionRecord.STAGE_TYPE_REM),
            ))
            if (back % 2 == 1L) {
                records += ExerciseSessionRecord(at(18), offset, at(18, 40), offset, meta("run-$day"), ExerciseSessionRecord.EXERCISE_TYPE_RUNNING)
                records += DistanceRecord(at(18), offset, at(18, 40), offset, Length.meters(6200.0 + back * 100), meta("dist-$day"))
            }
        }
        HealthConnectClient.getOrCreate(this).insertRecords(records)
    }
}
