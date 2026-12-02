package ch.rolfwalker.healthsync.core

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable

/** JSON der Sync-API (services/api/health_api/schemas.py). Zeiten als ISO 8601 in UTC. */
@Serializable data class DeviceInfo(val name: String, val platform: String = "android", val model: String? = null, @SerialName("app_version") val appVersion: String? = null)
@Serializable data class LoginRequest(val email: String, val password: String, val device: DeviceInfo? = null)
@Serializable data class RefreshRequest(@SerialName("refresh_token") val refreshToken: String)
@Serializable data class Tokens(
    @SerialName("access_token") val accessToken: String,
    @SerialName("refresh_token") val refreshToken: String,
    @SerialName("device_id") val deviceId: String? = null,
)

@Serializable data class Sample(
    @SerialName("hk_uuid") val uuid: String,
    val start: String,
    val end: String,
    val value: Double? = null,
    val unit: String? = null,
    @SerialName("category_value") val categoryValue: Int? = null,
    @SerialName("source_name") val sourceName: String? = null,
    @SerialName("source_bundle") val sourceBundle: String? = null,
    @SerialName("source_device") val sourceDevice: String? = null,
    @SerialName("source_record_id") val recordId: String,
)

@Serializable data class SampleBatch(
    @SerialName("batch_id") val batchId: String,
    @SerialName("device_id") val deviceId: String,
    @SerialName("data_type") val dataType: String,
    val samples: List<Sample> = emptyList(),
    @SerialName("replaced_record_ids") val replacedRecordIds: List<String> = emptyList(),
    @SerialName("deleted_record_ids") val deletedRecordIds: List<String> = emptyList(),
    @SerialName("history_complete") val historyComplete: Boolean = false,
)

@Serializable data class Workout(
    @SerialName("hk_uuid") val uuid: String,
    @SerialName("activity_type") val activityType: Int,
    @SerialName("activity_name") val activityName: String,
    val start: String,
    val end: String,
    @SerialName("duration_s") val durationS: Double,
    @SerialName("distance_m") val distanceM: Double? = null,
    @SerialName("energy_kcal") val energyKcal: Double? = null,
    @SerialName("elevation_gain_m") val elevationGainM: Double? = null,
    @SerialName("avg_hr") val avgHr: Double? = null,
    @SerialName("max_hr") val maxHr: Double? = null,
    @SerialName("source_name") val sourceName: String? = null,
    @SerialName("source_device") val sourceDevice: String? = null,
    @SerialName("source_record_id") val recordId: String,
)

@Serializable data class WorkoutBatch(
    @SerialName("batch_id") val batchId: String,
    @SerialName("device_id") val deviceId: String,
    val workouts: List<Workout> = emptyList(),
    @SerialName("replaced_record_ids") val replacedRecordIds: List<String> = emptyList(),
    @SerialName("deleted_record_ids") val deletedRecordIds: List<String> = emptyList(),
    @SerialName("history_complete") val historyComplete: Boolean = false,
)

@Serializable data class RoutePoint(val t: String, val lat: Double, val lon: Double, val alt: Double? = null, @SerialName("h_acc") val hAcc: Double? = null, @SerialName("v_acc") val vAcc: Double? = null)
@Serializable data class RouteChunk(@SerialName("device_id") val deviceId: String, val offset: Int, val points: List<RoutePoint>)
