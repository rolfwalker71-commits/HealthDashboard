package ch.rolfwalker.healthsync.ui

import android.content.Intent
import android.net.Uri
import android.os.Build
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.unit.dp
import androidx.health.connect.client.HealthConnectClient
import androidx.health.connect.client.PermissionController
import androidx.health.connect.client.contracts.ExerciseRouteRequestContract
import androidx.lifecycle.compose.LifecycleResumeEffect
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import ch.rolfwalker.healthsync.BuildConfig
import ch.rolfwalker.healthsync.HealthSyncApp
import ch.rolfwalker.healthsync.R
import ch.rolfwalker.healthsync.core.ApiException
import ch.rolfwalker.healthsync.core.DeviceInfo
import ch.rolfwalker.healthsync.health.Permissions
import ch.rolfwalker.healthsync.health.routePoints
import ch.rolfwalker.healthsync.sync.SyncRunner
import ch.rolfwalker.healthsync.sync.sendRoute
import kotlinx.coroutines.launch
import java.text.DecimalFormat
import java.text.DecimalFormatSymbols
import java.time.Instant
import java.time.ZoneId
import java.time.format.DateTimeFormatter
import java.util.Locale

private val DATE_TIME = DateTimeFormatter.ofPattern("dd.MM.yyyy HH:mm")
fun formatDateTime(millis: Long): String = DATE_TIME.format(Instant.ofEpochMilli(millis).atZone(ZoneId.systemDefault()))
fun formatCount(n: Int): String = DecimalFormat("#,##0", DecimalFormatSymbols(Locale.ROOT).apply { groupingSeparator = '’' }).format(n)

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        // Health Connect öffnet die App auch, um die Datennutzung zu erklären.
        val rationale = intent?.action in setOf("androidx.health.ACTION_SHOW_PERMISSIONS_RATIONALE", "android.intent.action.VIEW_PERMISSION_USAGE")
        setContent {
            Theme {
                Surface(Modifier.fillMaxSize()) {
                    if (rationale) Page(stringResource(R.string.privacy_title)) { Text(stringResource(R.string.privacy_body)) }
                    else Root(application as HealthSyncApp)
                }
            }
        }
    }
}

@Composable
private fun Theme(content: @Composable () -> Unit) {
    val teal = Color(0xFF0F766E)
    val scheme = if (isSystemInDarkTheme()) darkColorScheme(primary = Color(0xFF2DD4BF), onPrimary = Color(0xFF052E2B))
    else lightColorScheme(primary = teal)
    MaterialTheme(colorScheme = scheme, content = content)
}

@Composable
private fun Page(title: String, content: @Composable ColumnScope.() -> Unit) {
    Column(
        Modifier.fillMaxSize().safeDrawingPadding().verticalScroll(rememberScrollState()).padding(20.dp),
        verticalArrangement = Arrangement.spacedBy(14.dp),
    ) {
        Text(title, style = MaterialTheme.typography.headlineMedium, fontWeight = FontWeight.Bold)
        content()
    }
}

@Composable
private fun Section(title: String, content: @Composable ColumnScope.() -> Unit) {
    Card(Modifier.fillMaxWidth()) {
        Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            Text(title, style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.Bold)
            content()
        }
    }
}

@Composable
private fun Root(app: HealthSyncApp) {
    val lost by app.authLost.collectAsStateWithLifecycle()
    var signedIn by remember { mutableStateOf(app.credentials.signedIn) }
    LaunchedEffect(lost) { signedIn = app.credentials.signedIn }
    if (signedIn) Home(app) { signedIn = false } else Login(app) { signedIn = true }
}

@Composable
private fun Login(app: HealthSyncApp, onDone: () -> Unit) {
    var server by rememberSaveable { mutableStateOf(app.credentials.server) }
    var email by rememberSaveable { mutableStateOf(app.credentials.email) }
    var password by remember { mutableStateOf("") }
    var busy by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf<String?>(null) }
    val scope = rememberCoroutineScope()
    val invalidUrl = stringResource(R.string.error_url)
    val offline = stringResource(R.string.error_offline)
    val outdated = stringResource(R.string.error_server_old)

    Page(stringResource(R.string.app_name)) {
        Text(stringResource(R.string.login_intro))
        OutlinedTextField(server, { server = it }, Modifier.fillMaxWidth(), singleLine = true,
            label = { Text(stringResource(R.string.server)) }, placeholder = { Text("health.example.ch") },
            keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Uri))
        OutlinedTextField(email, { email = it }, Modifier.fillMaxWidth(), singleLine = true,
            label = { Text(stringResource(R.string.email)) }, keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Email))
        OutlinedTextField(password, { password = it }, Modifier.fillMaxWidth(), singleLine = true,
            label = { Text(stringResource(R.string.password)) }, visualTransformation = PasswordVisualTransformation(),
            keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Password))
        error?.let { Text(it, color = MaterialTheme.colorScheme.error) }
        Button(enabled = !busy && server.isNotBlank() && email.isNotBlank() && password.isNotEmpty(), modifier = Modifier.fillMaxWidth(), onClick = {
            busy = true
            error = null
            scope.launch {
                try {
                    app.api.login(server, email.trim(), password,
                        DeviceInfo(name = Build.MODEL.take(120), model = "${Build.MANUFACTURER} ${Build.MODEL}".take(64), appVersion = BuildConfig.VERSION_NAME))
                    SyncRunner.schedule(app, app.state.background)
                    onDone()
                } catch (e: ApiException) {
                    error = when {
                        e.message == "invalid_url" -> invalidUrl
                        e.serverOutdated -> outdated
                        else -> e.message
                    }
                } catch (e: Exception) {
                    error = "$offline (${e.message})"
                } finally {
                    busy = false
                }
            }
        }) { Text(stringResource(R.string.login)) }
    }
}

@Composable
private fun Home(app: HealthSyncApp, onSignedOut: () -> Unit) {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    val status = HealthConnectClient.getSdkStatus(context)
    val client = remember(status) { if (status == HealthConnectClient.SDK_AVAILABLE) HealthConnectClient.getOrCreate(context) else null }
    var granted by remember { mutableStateOf(emptySet<String>()) }
    var running by remember { mutableStateOf<String?>(null) }
    var message by remember { mutableStateOf<String?>(null) }
    var revision by remember { mutableIntStateOf(0) } // liest Zähler und Zeitpunkte neu
    var background by remember { mutableStateOf(app.state.background) }

    suspend fun refresh() { granted = client?.permissionController?.getGrantedPermissions() ?: emptySet(); revision++ }
    LifecycleResumeEffect(client) { val job = scope.launch { refresh() }; onPauseOrDispose { job.cancel() } }

    val permissions = rememberLauncherForActivityResult(PermissionController.createRequestPermissionResultContract()) { scope.launch { refresh() } }
    val doneText = stringResource(R.string.sync_done)
    val routeLauncher = rememberLauncherForActivityResult(ExerciseRouteRequestContract()) { route ->
        val (record, workout) = app.state.pendingRoutes().firstOrNull() ?: return@rememberLauncherForActivityResult
        val device = app.credentials.deviceId ?: return@rememberLauncherForActivityResult
        scope.launch {
            try {
                if (route != null) sendRoute(app.api, device, workout, routePoints(route))
                app.state.removePendingRoute(record)
            } catch (e: Exception) {
                message = e.message
            }
            revision++
        }
    }

    Page(stringResource(R.string.app_name)) {
        if (client == null) {
            Section(stringResource(R.string.hc_missing_title)) {
                Text(stringResource(R.string.hc_missing_body))
                Button(onClick = { context.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse("market://details?id=com.google.android.apps.healthdata"))) }) {
                    Text(stringResource(R.string.hc_install))
                }
            }
            return@Page
        }
        val readable = granted.count { it in Permissions.data }

        Section(stringResource(R.string.permissions)) {
            Text(stringResource(R.string.permissions_state, readable, Permissions.data.size))
            if (readable > 0 && Permissions.HISTORY !in granted) Text(stringResource(R.string.no_history), style = MaterialTheme.typography.bodySmall)
            if (readable > 0 && Permissions.BACKGROUND !in granted) Text(stringResource(R.string.no_background), style = MaterialTheme.typography.bodySmall)
            OutlinedButton(onClick = { permissions.launch(Permissions.all) }) { Text(stringResource(R.string.permissions_grant)) }
        }

        Section(stringResource(R.string.sync)) {
            val last = remember(revision) { app.state.lastSync }
            val error = remember(revision) { app.state.lastError }
            Text(if (last == 0L) stringResource(R.string.never) else stringResource(R.string.last_sync, formatDateTime(last)))
            running?.let {
                Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                    CircularProgressIndicator(Modifier.size(20.dp), strokeWidth = 2.dp)
                    Text(it)
                }
            }
            message?.let { Text(it) }
            error?.let { Text(stringResource(R.string.last_error, it), color = MaterialTheme.colorScheme.error) }
            Button(enabled = running == null && readable > 0, modifier = Modifier.fillMaxWidth(), onClick = {
                running = "…"
                message = null
                scope.launch {
                    try {
                        val result = SyncRunner.run(context) { type -> running = typeName(context, type) }
                        if (result != null) message = doneText.format(formatCount(result.uploaded))
                    } catch (e: Exception) {
                        message = e.message
                    } finally {
                        running = null
                        refresh()
                    }
                }
            }) { Text(stringResource(R.string.sync_now)) }
            val routes = remember(revision) { app.state.pendingRoutes() }
            if (routes.isNotEmpty()) {
                OutlinedButton(onClick = { routeLauncher.launch(routes.first().first) }) { Text(stringResource(R.string.release_route, routes.size)) }
            }
        }

        val counts = remember(revision) { app.state.counts().filterValues { it > 0 } }
        if (counts.isNotEmpty()) {
            Section(stringResource(R.string.transferred)) {
                counts.entries.sortedByDescending { it.value }.forEach { (type, count) ->
                    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
                        Text(typeName(context, type), Modifier.weight(1f))
                        Text(formatCount(count))
                    }
                }
            }
        }

        Section(stringResource(R.string.settings)) {
            Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                Text(stringResource(R.string.background_sync), Modifier.weight(1f))
                Switch(background, { background = it; app.state.background = it; SyncRunner.schedule(app, it) })
            }
            Text(stringResource(R.string.signed_in_as, app.credentials.email, app.credentials.server), style = MaterialTheme.typography.bodySmall)
            Text(stringResource(R.string.version, BuildConfig.VERSION_NAME, BuildConfig.VERSION_CODE), style = MaterialTheme.typography.bodySmall)
            TextButton(enabled = running == null, onClick = {
                scope.launch {
                    SyncRunner.schedule(app, false)
                    app.api.logout()
                    app.state.reset()
                    onSignedOut()
                }
            }) { Text(stringResource(R.string.logout)) }
        }

        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            Surface(color = Color.White, shape = MaterialTheme.shapes.small) {
                androidx.compose.foundation.Image(painterResource(R.drawable.health_connect_logo), null, Modifier.padding(4.dp).size(32.dp))
            }
            Text(stringResource(R.string.source_note), style = MaterialTheme.typography.bodySmall)
        }
    }
}
