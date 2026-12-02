package ch.rolfwalker.healthsync.health

import androidx.health.connect.client.permission.HealthPermission
import androidx.health.connect.client.records.ElevationGainedRecord
import androidx.health.connect.client.records.ExerciseSessionRecord

object Permissions {
    const val HISTORY = HealthPermission.PERMISSION_READ_HEALTH_DATA_HISTORY
    const val BACKGROUND = HealthPermission.PERMISSION_READ_HEALTH_DATA_IN_BACKGROUND

    val data: Set<String> = RECORD_SPECS.map { HealthPermission.getReadPermission(it.record) }.toSet() +
        HealthPermission.getReadPermission(ExerciseSessionRecord::class) +
        HealthPermission.getReadPermission(ElevationGainedRecord::class)

    val all: Set<String> = data + HISTORY + BACKGROUND
}
