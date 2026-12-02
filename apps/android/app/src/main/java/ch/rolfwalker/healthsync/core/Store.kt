package ch.rolfwalker.healthsync.core

import android.content.Context
import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import android.util.Base64
import androidx.core.content.edit
import java.security.KeyStore
import javax.crypto.Cipher
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey
import javax.crypto.spec.GCMParameterSpec

/** Anmeldung. Tokens liegen mit einem Schlüssel aus dem Android-Keystore verschlüsselt auf dem Gerät. */
class CredentialStore(context: Context) {
    private val prefs = context.getSharedPreferences("auth", Context.MODE_PRIVATE)

    val server: String get() = prefs.getString("server", "") ?: ""
    val email: String get() = prefs.getString("email", "") ?: ""
    val deviceId: String? get() = prefs.getString("device_id", null)
    val accessToken: String? get() = decrypt(prefs.getString("access", null))
    val refreshToken: String? get() = decrypt(prefs.getString("refresh", null))
    val signedIn: Boolean get() = deviceId != null && refreshToken != null

    fun save(server: String, email: String, tokens: Tokens) = prefs.edit(commit = true) {
        putString("server", server); putString("email", email); putString("device_id", tokens.deviceId)
        putString("access", encrypt(tokens.accessToken)); putString("refresh", encrypt(tokens.refreshToken))
    }

    fun update(tokens: Tokens) = prefs.edit(commit = true) {
        putString("access", encrypt(tokens.accessToken)); putString("refresh", encrypt(tokens.refreshToken))
    }

    /** Server und E-Mail bleiben für die nächste Anmeldung stehen. */
    fun clear() = prefs.edit(commit = true) { remove("access"); remove("refresh"); remove("device_id") }

    private fun key(): SecretKey {
        val store = KeyStore.getInstance("AndroidKeyStore").apply { load(null) }
        (store.getKey(ALIAS, null) as? SecretKey)?.let { return it }
        return KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, "AndroidKeyStore").run {
            init(KeyGenParameterSpec.Builder(ALIAS, KeyProperties.PURPOSE_ENCRYPT or KeyProperties.PURPOSE_DECRYPT)
                .setBlockModes(KeyProperties.BLOCK_MODE_GCM).setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE).build())
            generateKey()
        }
    }

    private fun encrypt(plain: String): String {
        val cipher = Cipher.getInstance(TRANSFORM).apply { init(Cipher.ENCRYPT_MODE, key()) }
        return Base64.encodeToString(cipher.iv + cipher.doFinal(plain.toByteArray()), Base64.NO_WRAP)
    }

    private fun decrypt(stored: String?): String? = stored?.let {
        runCatching {
            val data = Base64.decode(it, Base64.NO_WRAP)
            val cipher = Cipher.getInstance(TRANSFORM).apply { init(Cipher.DECRYPT_MODE, key(), GCMParameterSpec(128, data, 0, 12)) }
            String(cipher.doFinal(data, 12, data.size - 12))
        }.getOrNull()
    }

    private companion object {
        const val ALIAS = "healthsync.tokens"
        const val TRANSFORM = "AES/GCM/NoPadding"
    }
}

/** Fortschritt der Synchronisation (in Tests ersetzbar). */
interface SyncState {
    fun token(key: String): String?
    fun hadHistory(key: String): Boolean
    fun setToken(key: String, token: String?, history: Boolean)
    fun addCount(type: String, delta: Int)
    fun addPendingRoute(recordId: String, workoutUuid: String)
}

class PrefsSyncState(context: Context) : SyncState {
    private val prefs = context.getSharedPreferences("sync", Context.MODE_PRIVATE)

    override fun token(key: String): String? = prefs.getString("token.$key", null)
    override fun hadHistory(key: String) = prefs.getBoolean("history.$key", false)
    override fun setToken(key: String, token: String?, history: Boolean) = prefs.edit(commit = true) {
        if (token == null) remove("token.$key") else putString("token.$key", token)
        putBoolean("history.$key", history)
    }
    override fun addCount(type: String, delta: Int) = prefs.edit { putInt("count.$type", prefs.getInt("count.$type", 0) + delta) }

    fun counts(): Map<String, Int> = prefs.all.filterKeys { it.startsWith("count.") }.map { it.key.removePrefix("count.") to (it.value as Int) }.toMap()

    var lastSync: Long
        get() = prefs.getLong("last_sync", 0)
        set(value) = prefs.edit { putLong("last_sync", value) }
    var lastError: String?
        get() = prefs.getString("last_error", null)
        set(value) = prefs.edit { putString("last_error", value) }
    var background: Boolean
        get() = prefs.getBoolean("background", true)
        set(value) = prefs.edit { putBoolean("background", value) }

    /** Routen anderer Apps brauchen je Training eine Freigabe: «recordId|workoutUuid». */
    fun pendingRoutes(): List<Pair<String, String>> =
        prefs.getStringSet("routes", emptySet())!!.map { it.substringBefore('|') to it.substringAfter('|') }
    override fun addPendingRoute(recordId: String, workoutUuid: String) =
        prefs.edit { putStringSet("routes", prefs.getStringSet("routes", emptySet())!!.filterNot { it.startsWith("$recordId|") }.toSet() + "$recordId|$workoutUuid") }
    fun removePendingRoute(recordId: String) =
        prefs.edit { putStringSet("routes", prefs.getStringSet("routes", emptySet())!!.filterNot { it.startsWith("$recordId|") }.toSet()) }

    /** Nach Abmeldung: Das nächste Konto liest alles neu. */
    fun reset() = prefs.edit(commit = true) { clear() }
}
