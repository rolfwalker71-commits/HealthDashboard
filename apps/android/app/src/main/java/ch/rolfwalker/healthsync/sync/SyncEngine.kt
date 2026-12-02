package ch.rolfwalker.healthsync.sync

import androidx.health.connect.client.permission.HealthPermission
import androidx.health.connect.client.records.ExerciseSessionRecord
import androidx.health.connect.client.records.Record
import ch.rolfwalker.healthsync.core.*
import ch.rolfwalker.healthsync.health.*
import kotlinx.coroutines.CancellationException
import java.time.Duration
import java.time.Instant
import java.util.UUID
import kotlin.reflect.KClass

const val WORKOUTS = "HKWorkoutType"
private const val MAX_SAMPLES = 2000
private const val MAX_IDS = 1000
private const val MAX_WORKOUTS = 50
private const val MAX_POINTS = 2000

data class SyncResult(val uploaded: Int, val errors: List<String>)

/**
 * Je Record-Art: ohne Token alles lesen, danach nur Änderungen. Das Token wird erst gespeichert, wenn der Server
 * bestätigt hat. Wiederholtes Senden ist folgenlos: Der Server ersetzt je Record-ID.
 */
class SyncEngine(
    private val api: SyncApi,
    private val source: HealthSource,
    private val state: SyncState,
    private val deviceId: String,
    private val now: () -> Instant = Instant::now,
) {
    private var uploaded = 0

    suspend fun run(granted: Set<String>, progress: (String) -> Unit = {}): SyncResult {
        uploaded = 0
        val errors = mutableListOf<String>()
        val history = Permissions.HISTORY in granted
        for (spec in RECORD_SPECS) {
            if (HealthPermission.getReadPermission(spec.record) !in granted) continue
            progress(spec.types.first())
            attempt(spec.key, errors) { sync(spec.key, spec.record, history, { u, d, done -> sendSamples(spec, u, d, done) }) }
        }
        if (HealthPermission.getReadPermission(ExerciseSessionRecord::class) in granted) {
            progress(WORKOUTS)
            attempt("Workouts", errors) { sync("Workouts", ExerciseSessionRecord::class, history, ::sendWorkouts) }
        }
        return SyncResult(uploaded, errors)
    }

    private suspend fun attempt(name: String, errors: MutableList<String>, block: suspend () -> Unit) {
        try {
            block()
        } catch (e: CancellationException) {
            throw e
        } catch (e: ApiException) {
            if (e.code == 401 || e.code == 403) throw e // Anmeldung oder Gerät ungültig: Rest hätte keinen Sinn
            errors += "$name: ${e.message}"
        } catch (e: Exception) {
            errors += "$name: ${e.message ?: e.javaClass.simpleName}"
        }
    }

    private suspend fun sync(
        key: String, record: KClass<out Record>, history: Boolean,
        send: suspend (upserted: List<Record>, deleted: List<String>, historyComplete: Boolean) -> Unit,
    ) {
        var token = state.token(key)
        if (token != null && history && !state.hadHistory(key)) token = null // Verlauf neu erlaubt: alles nachholen
        if (token != null) {
            while (true) {
                val changes = source.changes(token!!)
                if (changes.expired) break // nach 30 Tagen ohne Sync: neu lesen
                send(changes.upserted, changes.deletedIds, false)
                token = changes.nextToken
                state.setToken(key, token, state.hadHistory(key))
                if (!changes.hasMore) return
            }
        }
        val fresh = source.changesToken(record) // vor dem Lesen holen, damit nichts dazwischenfällt
        // Ohne Verlaufsfreigabe erlaubt Health Connect nur 30 Tage vor der ersten Freigabe.
        val since = if (history) Instant.parse("2000-01-01T00:00:00Z") else now().minus(Duration.ofDays(30))
        var page: String? = null
        do {
            val result = source.read(record, since, page)
            page = result.next
            send(result.records, emptyList(), page == null)
        } while (page != null)
        state.setToken(key, fresh, history)
    }

    private suspend fun sendSamples(spec: RecordSpec<*>, upserted: List<Record>, deleted: List<String>, historyComplete: Boolean) {
        val mapped = upserted.map { r -> r.metadata.id to samplesOf(spec, r, source::appLabel) }
        for (type in spec.types) {
            val records = mapped.map { (id, all) -> id to all.filter { it.first == type }.map { it.second } }
            for (batch in batches(records, deleted)) {
                api.postSamples(SampleBatch(newId(), deviceId, type, batch.samples, batch.replaced, batch.deleted))
                state.addCount(type, batch.samples.size)
                uploaded += batch.samples.size
            }
            if (historyComplete) api.postSamples(SampleBatch(newId(), deviceId, type, historyComplete = true))
        }
    }

    private suspend fun sendWorkouts(upserted: List<Record>, deleted: List<String>, historyComplete: Boolean) {
        for (chunk in upserted.chunked(MAX_WORKOUTS)) {
            val data = chunk.map { source.workout(it) }
            api.postWorkouts(WorkoutBatch(newId(), deviceId, data.map { it.workout }, data.map { it.workout.recordId }))
            for (d in data) {
                d.route?.let { sendRoute(api, deviceId, d.workout.uuid, it) }
                if (d.routeNeedsConsent) state.addPendingRoute(d.workout.recordId, d.workout.uuid)
            }
            state.addCount(WORKOUTS, data.size)
            uploaded += data.size
        }
        for (chunk in deleted.chunked(MAX_IDS)) api.postWorkouts(WorkoutBatch(newId(), deviceId, deletedRecordIds = chunk))
        if (historyComplete) api.postWorkouts(WorkoutBatch(newId(), deviceId, historyComplete = true))
    }

    private fun newId() = UUID.randomUUID().toString()
}

suspend fun sendRoute(api: SyncApi, deviceId: String, workoutUuid: String, points: List<RoutePoint>) {
    points.chunked(MAX_POINTS).forEachIndexed { i, chunk -> api.postRoute(workoutUuid, RouteChunk(deviceId, i * MAX_POINTS, chunk)) }
}

data class Batch(val samples: List<Sample>, val replaced: List<String>, val deleted: List<String>)

/**
 * Packt Records in Pakete. Die Record-ID steht nur im ERSTEN Paket unter `replaced`, sonst würde ein späteres Paket
 * desselben (grossen) Records die zuvor gesendeten Werte wieder löschen.
 */
fun batches(records: List<Pair<String, List<Sample>>>, deleted: List<String>): List<Batch> {
    val out = mutableListOf<Batch>()
    var samples = mutableListOf<Sample>()
    var replaced = mutableListOf<String>()
    fun flush() {
        if (samples.isNotEmpty() || replaced.isNotEmpty()) out += Batch(samples, replaced, emptyList())
        samples = mutableListOf()
        replaced = mutableListOf()
    }
    for ((id, values) in records) {
        if (replaced.size >= MAX_IDS || samples.size >= MAX_SAMPLES) flush()
        replaced += id
        for (value in values) {
            if (samples.size >= MAX_SAMPLES) flush()
            samples += value
        }
    }
    flush()
    deleted.chunked(MAX_IDS).forEach { out += Batch(emptyList(), emptyList(), it) }
    return out
}
