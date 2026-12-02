package ch.rolfwalker.healthsync.core

import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext
import kotlinx.serialization.encodeToString
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import okhttp3.HttpUrl
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import java.io.IOException
import java.util.concurrent.TimeUnit

class ApiException(val code: Int, message: String) : IOException(message)

/** Das, was die Synchronisation vom Server braucht (in Tests ersetzbar). */
interface SyncApi {
    suspend fun postSamples(batch: SampleBatch)
    suspend fun postWorkouts(batch: WorkoutBatch)
    suspend fun postRoute(workoutUuid: String, chunk: RouteChunk)
}

val json = Json { ignoreUnknownKeys = true; encodeDefaults = true; explicitNulls = false }

class Api(private val credentials: CredentialStore, private val onAuthLost: () -> Unit) : SyncApi {
    private val http = OkHttpClient.Builder()
        .connectTimeout(15, TimeUnit.SECONDS).readTimeout(60, TimeUnit.SECONDS).writeTimeout(60, TimeUnit.SECONDS)
        .followSslRedirects(false)
        .build()
    private val refreshLock = Mutex()
    private val media = "application/json".toMediaType()

    private suspend fun call(server: HttpUrl, path: String, body: String?, token: String?): String = withContext(Dispatchers.IO) {
        val request = Request.Builder().url(server.newBuilder().addPathSegments(path).build())
        if (body != null) request.post(body.toRequestBody(media))
        if (token != null) request.header("Authorization", "Bearer $token")
        http.newCall(request.build()).execute().use { response ->
            val text = response.body.string()
            if (!response.isSuccessful) {
                val detail = runCatching { json.parseToJsonElement(text).jsonObject["detail"]?.jsonPrimitive?.content }.getOrNull()
                throw ApiException(response.code, detail ?: "HTTP ${response.code}")
            }
            text
        }
    }

    private fun server(): HttpUrl = ServerUrl.parse(credentials.server) ?: throw ApiException(0, "Ungültige Serveradresse")

    suspend fun login(server: String, email: String, password: String, device: DeviceInfo) {
        val url = ServerUrl.parse(server) ?: throw ApiException(0, "invalid_url")
        val text = call(url, "api/v1/auth/login", json.encodeToString(LoginRequest(email, password, device)), null)
        val tokens = json.decodeFromString<Tokens>(text)
        credentials.save(url.toString(), email, tokens)
    }

    suspend fun logout() {
        val refresh = credentials.refreshToken
        if (refresh != null) runCatching { call(server(), "api/v1/auth/logout", json.encodeToString(RefreshRequest(refresh)), null) }
        credentials.clear()
    }

    /** Refresh-Tokens rotieren: nur ein Erneuern gleichzeitig, das neue Paar sofort speichern. */
    private suspend fun refresh(stale: String?): String = refreshLock.withLock {
        val current = credentials.accessToken
        if (current != null && current != stale) return current
        val refresh = credentials.refreshToken ?: throw ApiException(401, "Nicht angemeldet")
        try {
            val tokens = json.decodeFromString<Tokens>(call(server(), "api/v1/auth/refresh", json.encodeToString(RefreshRequest(refresh)), null))
            credentials.update(tokens)
            tokens.accessToken
        } catch (e: ApiException) {
            if (e.code == 401) { credentials.clear(); onAuthLost() }
            throw e
        }
    }

    private suspend fun authorized(path: String, body: String? = null): String {
        val token = credentials.accessToken ?: refresh(null)
        return try {
            call(server(), path, body, token)
        } catch (e: ApiException) {
            if (e.code != 401) throw e
            call(server(), path, body, refresh(token))
        }
    }

    override suspend fun postSamples(batch: SampleBatch) { authorized("api/v1/sync/batches", json.encodeToString(batch)) }
    override suspend fun postWorkouts(batch: WorkoutBatch) { authorized("api/v1/sync/workouts", json.encodeToString(batch)) }
    override suspend fun postRoute(workoutUuid: String, chunk: RouteChunk) {
        authorized("api/v1/sync/workouts/$workoutUuid/route", json.encodeToString(chunk))
    }
}
