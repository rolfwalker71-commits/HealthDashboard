package ch.rolfwalker.healthsync.health

import androidx.health.connect.client.records.Record
import ch.rolfwalker.healthsync.core.RoutePoint
import ch.rolfwalker.healthsync.core.Workout
import java.time.Instant
import kotlin.reflect.KClass

data class RecordPage(val records: List<Record>, val next: String?)
data class Changes(val upserted: List<Record>, val deletedIds: List<String>, val nextToken: String, val hasMore: Boolean, val expired: Boolean)

/** `route == null` und `routeNeedsConsent`: Die Route gehört einer anderen App und braucht eine Freigabe. */
data class WorkoutData(val workout: Workout, val route: List<RoutePoint>?, val routeNeedsConsent: Boolean)

/** Abstraktion über Health Connect, damit die Synchronisation ohne Gerät testbar ist. */
interface HealthSource {
    suspend fun changesToken(record: KClass<out Record>): String
    suspend fun read(record: KClass<out Record>, since: Instant, page: String?): RecordPage
    suspend fun changes(token: String): Changes
    suspend fun workout(record: Record): WorkoutData
    fun appLabel(packageName: String): String?
}
