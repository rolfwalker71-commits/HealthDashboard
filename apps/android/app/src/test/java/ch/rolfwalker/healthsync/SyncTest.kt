package ch.rolfwalker.healthsync

import androidx.health.connect.client.permission.HealthPermission
import androidx.health.connect.client.records.*
import androidx.health.connect.client.records.metadata.Metadata
import androidx.health.connect.client.units.Percentage
import ch.rolfwalker.healthsync.core.*
import ch.rolfwalker.healthsync.health.*
import ch.rolfwalker.healthsync.sync.SyncEngine
import ch.rolfwalker.healthsync.sync.batches
import kotlinx.coroutines.test.runTest
import org.junit.Assert.*
import org.junit.Test
import java.time.Instant
import java.time.ZoneOffset
import kotlin.reflect.KClass

private val T0 = Instant.parse("2026-12-01T08:00:00Z")
private val STEPS_PERMISSION = HealthPermission.getReadPermission(StepsRecord::class)

private fun steps(count: Long = 100) = StepsRecord(T0, ZoneOffset.UTC, T0.plusSeconds(60), ZoneOffset.UTC, count, Metadata.manualEntry())
private fun spec(key: String) = RECORD_SPECS.first { it.key == key }

private class FakeState : SyncState {
    val tokens = mutableMapOf<String, String>()
    private val history = mutableMapOf<String, Boolean>()
    override fun token(key: String) = tokens[key]
    override fun hadHistory(key: String) = history[key] == true
    override fun setToken(key: String, token: String?, history: Boolean) {
        if (token == null) tokens.remove(key) else tokens[key] = token
        this.history[key] = history
    }
    override fun addCount(type: String, delta: Int) {}
    override fun addPendingRoute(recordId: String, workoutUuid: String) {}
}

private class FakeApi(var fail: Boolean = false) : SyncApi {
    val batches = mutableListOf<SampleBatch>()
    override suspend fun postSamples(batch: SampleBatch) {
        if (fail) throw ApiException(500, "kaputt")
        batches += batch
    }
    override suspend fun postWorkouts(batch: WorkoutBatch) {}
    override suspend fun postRoute(workoutUuid: String, chunk: RouteChunk) {}
}

private class FakeSource : HealthSource {
    var records: List<Record> = listOf(steps())
    var next = Changes(emptyList(), emptyList(), "t2", hasMore = false, expired = false)
    var reads = 0
    var since: Instant? = null
    override suspend fun changesToken(record: KClass<out Record>) = "t1"
    override suspend fun read(record: KClass<out Record>, since: Instant, page: String?): RecordPage {
        reads++
        this.since = since
        return RecordPage(records, null)
    }
    override suspend fun changes(token: String) = next
    override suspend fun workout(record: Record): WorkoutData = error("unused")
    override fun appLabel(packageName: String): String? = null
}

class SyncTest {
    private val state = FakeState()
    private val api = FakeApi()
    private val source = FakeSource()
    private val engine = SyncEngine(api, source, state, "device", now = { T0 })
    private val granted = setOf(STEPS_PERMISSION)

    @Test fun firstRunReadsThirtyDaysWithoutHistoryPermissionAndStoresToken() = runTest {
        assertEquals(1, engine.run(granted).uploaded)
        assertEquals(T0.minusSeconds(30L * 86400), source.since)
        assertEquals("t1", state.tokens["StepCount"])
        assertEquals(100.0, api.batches.first().samples.single().value!!, 0.0)
        assertTrue(api.batches.last().historyComplete)
    }

    @Test fun tokenIsNotStoredWhenTheServerRejects() = runTest {
        api.fail = true
        assertEquals(1, engine.run(granted).errors.size)
        assertNull(state.token("StepCount"))
    }

    @Test fun changesSendDeletionsAndAdvanceTheToken() = runTest {
        engine.run(granted)
        api.batches.clear()
        source.next = Changes(emptyList(), listOf("gone"), "t2", hasMore = false, expired = false)
        engine.run(granted)
        assertEquals(listOf("gone"), api.batches.single().deletedRecordIds)
        assertEquals("t2", state.tokens["StepCount"])
        assertEquals(1, source.reads)
    }

    @Test fun expiredTokenAndNewHistoryPermissionReadEverythingAgain() = runTest {
        engine.run(granted)
        source.next = Changes(emptyList(), emptyList(), "x", hasMore = false, expired = true)
        engine.run(granted)
        assertEquals(2, source.reads)
        engine.run(granted + Permissions.HISTORY)
        assertEquals(3, source.reads)
        assertEquals(Instant.parse("2000-01-01T00:00:00Z"), source.since)
    }

    @Test fun recordIdIsReplacedOnlyInItsFirstBatch() {
        val sample = Sample("u", "s", "e", recordId = "big")
        val out = batches(listOf("big" to List(4500) { sample }, "empty" to emptyList()), listOf("d"))
        assertEquals(listOf(2000, 2000, 500, 0), out.map { it.samples.size })
        assertEquals(listOf("big"), out[0].replaced)
        assertEquals(emptyList<String>(), out[1].replaced)
        assertEquals(listOf("empty"), out[2].replaced) // Record ohne Werte: alte Werte trotzdem ersetzen
        assertEquals(listOf("d"), out[3].deleted)
    }

    @Test fun fractionsSleepStagesAndStableIds() {
        val oxygen = OxygenSaturationRecord(T0, ZoneOffset.UTC, Percentage(97.0), Metadata.manualEntry())
        assertEquals(0.97, spec("OxygenSaturation").valuesOf(oxygen).single().value!!, 1e-9)
        val sleep = SleepSessionRecord(T0, ZoneOffset.UTC, T0.plusSeconds(7200), ZoneOffset.UTC, Metadata.manualEntry(), stages = listOf(
            SleepSessionRecord.Stage(T0, T0.plusSeconds(3600), SleepSessionRecord.STAGE_TYPE_DEEP),
            SleepSessionRecord.Stage(T0.plusSeconds(3600), T0.plusSeconds(7200), SleepSessionRecord.STAGE_TYPE_OUT_OF_BED),
        ))
        assertEquals(listOf(0, 4), spec("Sleep").valuesOf(sleep).map { it.category })
        assertEquals(stableUuid("a", "t", 0), stableUuid("a", "t", 0))
        assertNotEquals(stableUuid("a", "t", 0), stableUuid("a", "t", 1))
        assertEquals(37 to "running", sportOf(ExerciseSessionRecord.EXERCISE_TYPE_RUNNING))
    }

    @Test fun oldServerIsRecognisedFromTheValidationError() {
        val old = """{"detail":[{"type":"string_pattern_mismatch","loc":["body","device","platform"],"msg":"String should match pattern"}]}"""
        assertTrue(ApiException(422, errorDetail(old)!!).serverOutdated)
        val mail = """{"detail":[{"loc":["body","email"],"msg":"value is not a valid email address"}]}"""
        assertEquals("body.email: value is not a valid email address", errorDetail(mail))
        assertFalse(ApiException(422, errorDetail(mail)!!).serverOutdated)
        assertEquals("E-Mail oder Passwort ist falsch.", errorDetail("""{"detail":"E-Mail oder Passwort ist falsch."}"""))
        assertNull(errorDetail("<html>"))
    }

    @Test fun httpOnlyInTheLocalNetwork() {
        assertEquals("https://health.example.ch/", ServerUrl.parse("health.example.ch/").toString())
        assertNotNull(ServerUrl.parse("http://192.168.1.20:8080"))
        assertNull(ServerUrl.parse("http://health.example.ch"))
        assertNull(ServerUrl.parse("http://10.example.ch"))
    }

    @Test fun mappedTypesExistInTheCatalogForHealthConnect() {
        val catalog = java.io.File("src/main/assets/catalog.json").readText()
        RECORD_SPECS.flatMap { it.types }.forEach { type ->
            val entry = catalog.substringAfter("\"id\": \"$type\"", "").substringBefore("\"id\":")
            assertTrue("$type fehlt für health_connect", "health_connect" in entry)
        }
    }
}
