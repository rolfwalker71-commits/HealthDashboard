package ch.rolfwalker.healthsync.sync

import android.content.Context
import androidx.health.connect.client.HealthConnectClient
import androidx.work.*
import ch.rolfwalker.healthsync.HealthSyncApp
import ch.rolfwalker.healthsync.health.HealthConnectSource
import ch.rolfwalker.healthsync.health.Permissions
import kotlinx.coroutines.sync.Mutex
import java.util.concurrent.TimeUnit

/** Gemeinsamer Ablauf für die Taste in der App und den Hintergrundauftrag; nie zwei gleichzeitig. */
object SyncRunner {
    private val lock = Mutex()

    suspend fun run(context: Context, progress: (String) -> Unit = {}): SyncResult? {
        val app = context.applicationContext as HealthSyncApp
        val deviceId = app.credentials.deviceId ?: return null
        if (HealthConnectClient.getSdkStatus(app) != HealthConnectClient.SDK_AVAILABLE) return null
        if (!lock.tryLock()) return null
        try {
            val client = HealthConnectClient.getOrCreate(app)
            val granted = client.permissionController.getGrantedPermissions()
            if (granted.none { it in Permissions.data }) return null
            val result = SyncEngine(app.api, HealthConnectSource(app, client), app.state, deviceId).run(granted, progress)
            app.state.lastError = result.errors.firstOrNull()
            if (result.errors.isEmpty()) app.state.lastSync = System.currentTimeMillis()
            return result
        } catch (e: Exception) {
            app.state.lastError = e.message ?: e.javaClass.simpleName
            throw e
        } finally {
            lock.unlock()
        }
    }

    /** Stündlich, wenn Netz da ist. Android entscheidet über den genauen Zeitpunkt. */
    fun schedule(context: Context, enabled: Boolean) {
        val work = WorkManager.getInstance(context)
        if (!enabled) {
            work.cancelUniqueWork("sync")
            return
        }
        val request = PeriodicWorkRequestBuilder<SyncWorker>(1, TimeUnit.HOURS)
            .setConstraints(Constraints.Builder().setRequiredNetworkType(NetworkType.CONNECTED).build()).build()
        work.enqueueUniquePeriodicWork("sync", ExistingPeriodicWorkPolicy.UPDATE, request)
    }
}

class SyncWorker(context: Context, params: WorkerParameters) : CoroutineWorker(context, params) {
    override suspend fun doWork(): Result {
        // Ohne Hintergrundfreigabe darf Health Connect nur im Vordergrund gelesen werden.
        if (HealthConnectClient.getSdkStatus(applicationContext) != HealthConnectClient.SDK_AVAILABLE) return Result.success()
        val granted = HealthConnectClient.getOrCreate(applicationContext).permissionController.getGrantedPermissions()
        if (Permissions.BACKGROUND !in granted) return Result.success()
        return try {
            SyncRunner.run(applicationContext)
            Result.success()
        } catch (e: java.io.IOException) {
            Result.retry()
        } catch (e: Exception) {
            Result.failure()
        }
    }
}
