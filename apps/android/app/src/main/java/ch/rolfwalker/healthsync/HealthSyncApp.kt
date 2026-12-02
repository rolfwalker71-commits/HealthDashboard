package ch.rolfwalker.healthsync

import android.app.Application
import ch.rolfwalker.healthsync.core.Api
import ch.rolfwalker.healthsync.core.CredentialStore
import ch.rolfwalker.healthsync.core.PrefsSyncState
import ch.rolfwalker.healthsync.sync.SyncRunner
import kotlinx.coroutines.flow.MutableStateFlow

class HealthSyncApp : Application() {
    val credentials by lazy { CredentialStore(this) }
    val state by lazy { PrefsSyncState(this) }
    /** Zählt hoch, wenn der Server die Anmeldung beendet hat. */
    val authLost = MutableStateFlow(0)
    val api by lazy { Api(credentials) { SyncRunner.schedule(this, false); authLost.value++ } }

    override fun onCreate() {
        super.onCreate()
        if (credentials.signedIn) SyncRunner.schedule(this, state.background)
    }
}
