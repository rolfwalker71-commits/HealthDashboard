package ch.rolfwalker.healthsync.health

import android.content.Context
import android.content.pm.PackageManager
import androidx.health.connect.client.HealthConnectClient
import androidx.health.connect.client.changes.DeletionChange
import androidx.health.connect.client.changes.UpsertionChange
import androidx.health.connect.client.permission.HealthPermission
import androidx.health.connect.client.records.*
import androidx.health.connect.client.request.AggregateRequest
import androidx.health.connect.client.request.ChangesTokenRequest
import androidx.health.connect.client.request.ReadRecordsRequest
import androidx.health.connect.client.time.TimeRangeFilter
import ch.rolfwalker.healthsync.core.RoutePoint
import ch.rolfwalker.healthsync.core.Workout
import java.time.Duration
import java.time.Instant
import kotlin.reflect.KClass

fun routePoints(route: ExerciseRoute): List<RoutePoint> = route.route.map {
    RoutePoint(it.time.toString(), it.latitude, it.longitude, it.altitude?.inMeters, it.horizontalAccuracy?.inMeters, it.verticalAccuracy?.inMeters)
}

class HealthConnectSource(private val context: Context, private val client: HealthConnectClient) : HealthSource {
    override suspend fun changesToken(record: KClass<out Record>) = client.getChangesToken(ChangesTokenRequest(setOf(record)))

    override suspend fun read(record: KClass<out Record>, since: Instant, page: String?): RecordPage {
        val response = client.readRecords(
            ReadRecordsRequest(record, TimeRangeFilter.after(since), pageSize = 500, pageToken = page))
        return RecordPage(response.records, response.pageToken?.ifEmpty { null })
    }

    override suspend fun changes(token: String): Changes {
        val response = client.getChanges(token)
        return Changes(
            upserted = response.changes.filterIsInstance<UpsertionChange>().map { it.record },
            deletedIds = response.changes.filterIsInstance<DeletionChange>().map { it.recordId },
            nextToken = response.nextChangesToken, hasMore = response.hasMore, expired = response.changesTokenExpired,
        )
    }

    override suspend fun workout(record: Record): WorkoutData {
        val s = record as ExerciseSessionRecord
        val granted = client.permissionController.getGrantedPermissions()
        // Nur freigegebene Kennzahlen abfragen, und nur aus der App, die das Training geschrieben hat.
        val metrics = buildSet {
            if (HealthPermission.getReadPermission(DistanceRecord::class) in granted) add(DistanceRecord.DISTANCE_TOTAL)
            if (HealthPermission.getReadPermission(ActiveCaloriesBurnedRecord::class) in granted) add(ActiveCaloriesBurnedRecord.ACTIVE_CALORIES_TOTAL)
            if (HealthPermission.getReadPermission(ElevationGainedRecord::class) in granted) add(ElevationGainedRecord.ELEVATION_GAINED_TOTAL)
            if (HealthPermission.getReadPermission(HeartRateRecord::class) in granted) { add(HeartRateRecord.BPM_AVG); add(HeartRateRecord.BPM_MAX) }
        }
        val sums = if (metrics.isEmpty() || !s.endTime.isAfter(s.startTime)) null else runCatching {
            client.aggregate(AggregateRequest(metrics, TimeRangeFilter.between(s.startTime, s.endTime), setOf(s.metadata.dataOrigin)))
        }.getOrNull()
        val (type, name) = sportOf(s.exerciseType)
        val workout = Workout(
            uuid = stableUuid(s.metadata.id, "workout", 0), activityType = type, activityName = name,
            start = s.startTime.toString(), end = s.endTime.toString(),
            durationS = Duration.between(s.startTime, s.endTime).toMillis() / 1000.0,
            distanceM = sums?.get(DistanceRecord.DISTANCE_TOTAL)?.inMeters,
            energyKcal = sums?.get(ActiveCaloriesBurnedRecord.ACTIVE_CALORIES_TOTAL)?.inKilocalories,
            elevationGainM = sums?.get(ElevationGainedRecord.ELEVATION_GAINED_TOTAL)?.inMeters,
            avgHr = sums?.get(HeartRateRecord.BPM_AVG)?.toDouble(), maxHr = sums?.get(HeartRateRecord.BPM_MAX)?.toDouble(),
            sourceName = sourceName(s.metadata.dataOrigin.packageName, ::appLabel).take(120),
            sourceDevice = deviceName(s.metadata.device)?.take(120), recordId = s.metadata.id,
        )
        val result = s.exerciseRouteResult
        return WorkoutData(workout, (result as? ExerciseRouteResult.Data)?.let { routePoints(it.exerciseRoute) },
            result is ExerciseRouteResult.ConsentRequired)
    }

    override fun appLabel(packageName: String): String? = try {
        val pm = context.packageManager
        pm.getApplicationLabel(pm.getApplicationInfo(packageName, 0)).toString()
    } catch (_: PackageManager.NameNotFoundException) {
        null
    }
}
