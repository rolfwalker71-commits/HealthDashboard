import Foundation
import HealthSyncKit
import Observation
import SwiftUI
import UIKit
import UserNotifications
import WidgetKit

enum Reachability {
    case unknown, reachable, unreachable
}

enum TypeAvailability {
    case supported, unavailableOnDevice, notSupported, staysLocal
}

enum TypeSyncStatus {
    case running, waiting, complete, failed, notStarted
}

enum ConnectionTestResult: Equatable {
    case ok
    case failed(String)
}

@MainActor
@Observable
final class AppModel {
    static let shared = AppModel()

    // MARK: Einstellungen (UserDefaults)
    var serverURLString: String
    private(set) var language: AppLanguage
    private(set) var autoSync: Bool
    private(set) var wifiOnly: Bool

    // MARK: Zustand
    private(set) var credentials: Credentials?
    private(set) var snapshot = SyncSnapshot()
    private(set) var reachability = Reachability.unknown
    private(set) var isOnline = true
    private(set) var isWifi = true
    private(set) var supportedIDs: Set<String> = []
    private(set) var requestState = AuthorizationRequestState.unknown
    /// Wird wahr, sobald der Anfragestatus von Health einmal abgefragt wurde.
    private(set) var requestStateResolved = false
    private(set) var startupProblem: String?

    // Geräte-Tab
    private(set) var devices: [DeviceDTO] = []
    private(set) var deviceLastSync: [UUID: Date] = [:]
    private(set) var sessions: [SessionDTO] = []
    private(set) var devicesError: String?
    private(set) var isLoadingDevices = false

    let catalog: Catalog
    private let healthKit = HealthKitService()
    private let credentialStore = CredentialStore(secrets: KeychainStore())
    private let defaults = UserDefaults.standard
    private let network = NetworkMonitor()
    private var store: SyncStore?
    private var client: APIClient?
    private var engine: SyncEngine?
    private var bootstrapped = false
    private var snapshotRefreshPending = false

    var isSignedIn: Bool { credentials != nil }
    /// Einrichtung zeigen, solange nicht angemeldet oder der Health-Zugriff noch nie angefragt wurde.
    var needsOnboarding: Bool { !isSignedIn || requestState == .shouldRequest }
    var isRunning: Bool { snapshot.isRunning }

    private init() {
        serverURLString = defaults.string(forKey: "serverURL") ?? ""
        language = AppLanguage(rawValue: defaults.string(forKey: "language") ?? "") ?? .system
        autoSync = defaults.object(forKey: "autoSync") as? Bool ?? true
        wifiOnly = defaults.bool(forKey: "wifiOnly")
        do {
            catalog = try Catalog.bundled()
        } catch {
            // Das Bundle ist fehlerhaft; ohne Katalog läuft nichts, die App zeigt das an.
            catalog = (try? Catalog.decode(from: Data(#"{"version":0,"note":null,"units":[],"types":[]}"#.utf8)))!
            startupProblem = "catalog"
        }
        credentials = credentialStore.load()
        do {
            store = try SyncStore(directory: SyncStore.defaultDirectory())
        } catch {
            startupProblem = "store"
        }
    }

    // MARK: Start

    /// Wird bei jedem Start aufgerufen (auch bei Hintergrund-Starts durch HealthKit).
    func bootstrap() {
        guard !bootstrapped else { return }
        bootstrapped = true
        network.start { status in
            Task { @MainActor in AppModel.shared.networkChanged(status) }
        }
        Task {
            supportedIDs = Set(await healthKit.supportedTypes(in: catalog).map(\.id))
            await refreshRequestState()
        }
        // Nach dem Entsperren ist die Health-Datenbank wieder lesbar: ein zurückgestellter Sync läuft dann nach.
        NotificationCenter.default.addObserver(forName: UIApplication.protectedDataDidBecomeAvailableNotification, object: nil, queue: .main) { _ in
            Task { @MainActor in await AppModel.shared.sync(.foreground) }
        }
        guard credentials != nil else { return }
        configureSession()
        startObserving()
        Task { await sync(.launch) }
    }

    func didBecomeActive() async {
        guard isSignedIn else { return }
        await refreshSnapshot()
        await sync(.foreground)
        await refreshRequestState()
    }

    private func networkChanged(_ status: NetworkMonitor.Status) {
        let wasOnline = isOnline
        isOnline = status.isOnline
        isWifi = status.isWifi
        if status.isOnline, !wasOnline { Task { await sync(.network) } }
    }

    private func configureSession() {
        guard let store, let url = try? ServerURL.validate(serverURLString) else { return }
        let client = APIClient(
            serverURL: url, credentialStore: credentialStore,
            onAuthLost: { Task { @MainActor in AppModel.shared.authLost() } }
        )
        let store2 = credentialStore
        let engine = SyncEngine(
            api: client, store: store, source: healthKit, catalog: catalog,
            deviceID: { store2.load()?.deviceID }
        )
        self.client = client
        self.engine = engine
        Task {
            await engine.setChangeHandler { Task { @MainActor in AppModel.shared.scheduleSnapshotRefresh() } }
            await refreshSnapshot()
        }
    }

    private func startObserving() {
        healthKit.startObserving(catalog: catalog) { _, done in
            Task { @MainActor in
                await AppModel.shared.sync(.observer)
                done()
            }
        }
    }

    // MARK: Synchronisation

    private func isAllowed(_ trigger: SyncTrigger) -> Bool {
        switch trigger {
        case .manual: return true
        case .launch, .foreground: return !wifiOnly || isWifi
        case .observer, .background, .network: return autoSync && (!wifiOnly || isWifi)
        }
    }

    @discardableResult
    func sync(_ trigger: SyncTrigger) async -> SyncOutcome? {
        guard let engine, isSignedIn, isAllowed(trigger) else { return nil }
        // Ohne Freigabe in Health scheitert jede Abfrage mit HKError 5 (authorization not determined).
        if trigger != .manual {
            if requestState == .unknown { await refreshRequestState() }
            if requestState == .shouldRequest { return nil }
        }
        let outcome = await engine.run(trigger: trigger)
        switch outcome {
        case .completed, .completedWithErrors: reachability = .reachable
        case .offline: reachability = .unreachable
        case .notAuthenticated: authLost()
        case .cancelled, .skippedBackoff, .deferred: break
        }
        await refreshSnapshot()
        publishWidgetStatus()
        await evaluateAlerts()
        return outcome
    }

    func syncInBackground() async -> SyncOutcome? {
        bootstrap()
        return await sync(.background)
    }

    func refreshSnapshot() async {
        if let engine { snapshot = await engine.snapshot() }
    }

    func scheduleSnapshotRefresh() {
        guard !snapshotRefreshPending else { return }
        snapshotRefreshPending = true
        Task {
            try? await Task.sleep(for: .milliseconds(300))
            snapshotRefreshPending = false
            await refreshSnapshot()
        }
    }

    // MARK: Berechtigungen

    func requestHealthAuthorization() async {
        try? await healthKit.requestAuthorization(catalog: catalog)
        await refreshRequestState()
        startObserving()
        await sync(.manual)
    }

    func refreshRequestState() async {
        requestState = await healthKit.authorizationRequestState(catalog: catalog)
        requestStateResolved = true
    }

    var healthDataAvailable: Bool { HealthKitService.isAvailable }

    func availability(of type: CatalogType) -> TypeAvailability {
        switch type.sync {
        case .unsupported: .notSupported
        case .localOnly: .staysLocal
        case .sync, .adapter: supportedIDs.contains(type.id) ? .supported : .unavailableOnDevice
        }
    }

    func status(of type: CatalogType) -> TypeSyncStatus {
        let state = snapshot.states[type.id]
        if snapshot.isRunning, snapshot.currentTypeID == type.id { return .running }
        if state?.lastError != nil { return .failed }
        if (snapshot.queue.batchesByType[type.id] ?? 0) > 0 { return .waiting }
        if state?.historyComplete == true { return .complete }
        return .notStarted
    }

    var supportedTypes: [CatalogType] { catalog.importTypes.filter { supportedIDs.contains($0.id) } }
    var completedTypeCount: Int { supportedTypes.filter { snapshot.states[$0.id]?.historyComplete == true }.count }
    var failedTypeCount: Int { supportedTypes.filter { snapshot.states[$0.id]?.lastError != nil }.count }
    var currentTypeName: String? {
        snapshot.currentTypeID.flatMap { catalog.type(id: $0) }.map { $0.displayName(language: effectiveLanguage) }
    }

    func typeName(_ type: CatalogType) -> String { type.displayName(language: effectiveLanguage) }
    func groupName(_ group: String) -> String { tr("group.\(group)") }

    // MARK: Anmeldung

    func connectionTest(urlText: String) async -> ConnectionTestResult {
        do {
            let url = try ServerURL.validate(urlText)
            try await APIClient(serverURL: url, credentialStore: credentialStore).health()
            return .ok
        } catch {
            return .failed(describe(error))
        }
    }

    func login(urlText: String, email: String, password: String) async -> String? {
        do {
            let url = try ServerURL.validate(urlText)
            let normalized = url.absoluteString
            let tmp = APIClient(serverURL: url, credentialStore: credentialStore)
            let device = DeviceInfo(
                name: Self.deviceName, platform: "ios", model: Self.modelIdentifier, appVersion: Self.appVersion
            )
            let trimmedEmail = email.trimmingCharacters(in: .whitespacesAndNewlines)
            let creds = try await tmp.login(email: trimmedEmail, password: password, device: device)

            // Anderes Konto oder anderer Server: alter Sync-Zustand gehört nicht mehr dazu.
            let identity = "\(normalized)|\(creds.email.lowercased())"
            if let last = defaults.string(forKey: "identity"), last != identity { try? await store?.resetAll() }
            defaults.set(identity, forKey: "identity")
            defaults.set(normalized, forKey: "serverURL")
            serverURLString = normalized
            defaults.set(Date(), forKey: "signedInAt")
            credentials = creds
            reachability = .reachable
            configureSession()
            startObserving()
            await requestNotificationPermission()
            // Ohne Health-Freigabe (Einrichtung, Schritt 3) gäbe der Sync nur Fehler; er startet nach der Freigabe.
            if requestState != .shouldRequest { Task { await sync(.manual) } }
            return nil
        } catch {
            return describe(error)
        }
    }

    /// Meldet ab. `clearQueue`: ausstehende Pakete verwerfen (sie werden bei Bedarf neu gelesen).
    func logout(clearQueue: Bool) async {
        await client?.logout()
        healthKit.stopObserving()
        if clearQueue { try? await store?.clearQueue() }
        engine = nil
        client = nil
        credentials = nil
        snapshot = SyncSnapshot()
        WidgetStatus.clear()
        WidgetCenter.shared.reloadAllTimelines()
        UNUserNotificationCenter.current().removePendingNotificationRequests(withIdentifiers: [Self.staleReminderID])
        devices = []
        sessions = []
        reachability = .unknown
    }

    private func authLost() {
        guard credentials != nil else { return }
        credentials = nil
        engine = nil
        client = nil
        healthKit.stopObserving()
        notify(id: "auth", title: tr("notify.auth.title"), body: tr("notify.auth.body"))
    }

    // MARK: Einstellungen setzen

    func setLanguage(_ value: AppLanguage) {
        language = value
        defaults.set(value.rawValue, forKey: "language")
    }

    func setAutoSync(_ value: Bool) {
        autoSync = value
        defaults.set(value, forKey: "autoSync")
        if value { BackgroundScheduler.scheduleAll() }
    }

    func setWifiOnly(_ value: Bool) {
        wifiOnly = value
        defaults.set(value, forKey: "wifiOnly")
    }

    func clearQueueOnly() async {
        try? await store?.clearQueue()
        await refreshSnapshot()
    }

    // MARK: Geräte

    func loadDevices() async {
        guard let client else { return }
        isLoadingDevices = true
        defer { isLoadingDevices = false }
        do {
            devices = try await client.devices()
            sessions = try await client.sessions()
            if let status = try? await client.syncStatus() {
                deviceLastSync = Dictionary(
                    status.devices.compactMap { d in d.lastSyncedAt.map { (d.deviceID, $0) } },
                    uniquingKeysWith: { a, _ in a }
                )
            }
            devicesError = nil
            reachability = .reachable
        } catch {
            devicesError = describe(error)
        }
    }

    var currentDeviceID: UUID? { credentials?.deviceID }

    /// Deregistriert ein Gerät; beim aktuellen Gerät folgt die Abmeldung.
    func deregister(_ device: DeviceDTO) async {
        guard let client else { return }
        do {
            try await client.deleteDevice(id: device.id)
            if device.id == currentDeviceID {
                await logout(clearQueue: false)
            } else {
                await loadDevices()
            }
        } catch {
            devicesError = describe(error)
        }
    }

    func revoke(_ session: SessionDTO) async {
        guard let client else { return }
        do {
            try await client.revokeSession(chainID: session.chainID)
            await loadDevices()
        } catch {
            devicesError = describe(error)
        }
    }

    // MARK: Fehlertexte

    func describe(_ error: Error) -> String {
        guard let api = error as? APIError else { return tr("error.generic") }
        switch api {
        case .invalidServerURL: return tr("error.invalidURL")
        case .insecureServerURL: return tr("error.insecure")
        case .offline: return tr("error.offline")
        case .unauthorized: return tr("error.unauthorized")
        case .decoding: return tr("error.decoding")
        case .http(let status, let detail):
            if status == 429 { return tr("error.rateLimited") }
            if let detail { return detail }
            return tr("error.http", status)
        }
    }

    // MARK: Benachrichtigungen (sparsam)

    private func requestNotificationPermission() async {
        _ = try? await UNUserNotificationCenter.current().requestAuthorization(options: [.alert])
    }

    static let staleReminderID = "stale-reminder"
    private static let staleAfter: TimeInterval = Double(WidgetStatus.staleAfterHours) * 3600

    /// Hinweis, wenn seit über 48 h trotz Anmeldung und Health-Freigabe nichts erfolgreich synchronisiert wurde
    /// (höchstens einmal je 24 h). Zusätzlich liegt eine geplante Mitteilung bereit, die auch ohne App-Start auslöst.
    private func evaluateAlerts() async {
        guard isSignedIn, requestState == .requested else { return }
        let reference = snapshot.meta.lastSuccessAt ?? defaults.object(forKey: "signedInAt") as? Date
        scheduleStaleReminder(reference: reference)
        guard isOnline, !snapshot.isRunning else { return }
        guard let reference, Date().timeIntervalSince(reference) > Self.staleAfter else { return }
        let last = defaults.object(forKey: "lastStaleNotice") as? Date
        guard last == nil || Date().timeIntervalSince(last!) > 24 * 3600 else { return }
        defaults.set(Date(), forKey: "lastStaleNotice")
        notify(id: "stale", title: tr("notify.stale.title"), body: tr("notify.stale.body"))
    }

    /// Plant die Mitteilung 48 h nach der letzten Synchronisation; jeder Erfolg verschiebt sie.
    private func scheduleStaleReminder(reference: Date?) {
        let center = UNUserNotificationCenter.current()
        center.removePendingNotificationRequests(withIdentifiers: [Self.staleReminderID])
        // Ist die Frist schon verstrichen, übernimmt der direkte Hinweis in evaluateAlerts.
        guard let reference else { return }
        let delay = reference.addingTimeInterval(Self.staleAfter).timeIntervalSinceNow
        guard delay > 60 else { return }
        let content = UNMutableNotificationContent()
        content.title = tr("notify.stale.title")
        content.body = tr("notify.stale.body")
        let trigger = UNTimeIntervalNotificationTrigger(timeInterval: delay, repeats: false)
        center.add(UNNotificationRequest(identifier: Self.staleReminderID, content: content, trigger: trigger))
    }

    // MARK: Widget

    /// Schreibt den kleinen Status (ohne Gesundheitswerte) für das Widget und lädt dessen Timelines neu.
    private func publishWidgetStatus() {
        let snap = snapshot
        let state: WidgetSyncState
        if failedTypeCount > 0 || snap.lastOutcome == .offline {
            state = .error
        } else if snap.meta.lastSuccessAt == nil || snap.queue.batchCount > 0 {
            state = .pending
        } else {
            state = .ok
        }
        WidgetStatus(
            lastSuccessAt: snap.meta.lastSuccessAt, syncedCount: snap.totalSynced, state: state,
            historyPercent: WidgetStatus.percent(done: completedTypeCount, total: supportedTypes.count)
        ).save()
        WidgetCenter.shared.reloadAllTimelines()
    }

    private func notify(id: String, title: String, body: String) {
        let content = UNMutableNotificationContent()
        content.title = title
        content.body = body
        let request = UNNotificationRequest(identifier: id, content: content, trigger: nil)
        UNUserNotificationCenter.current().add(request)
    }

    // MARK: Geräteinformationen

    static var deviceName: String {
        let name = UIDevice.current.name.trimmingCharacters(in: .whitespaces)
        return name.isEmpty ? "iPhone" : name
    }

    static var modelIdentifier: String {
        var info = utsname()
        uname(&info)
        return withUnsafeBytes(of: &info.machine) { raw in
            String(decoding: raw.prefix(while: { $0 != 0 }), as: UTF8.self)
        }
    }

    static var version: String { Bundle.main.object(forInfoDictionaryKey: "CFBundleShortVersionString") as? String ?? "?" }
    static var build: String { Bundle.main.object(forInfoDictionaryKey: "CFBundleVersion") as? String ?? "?" }
    static var appVersion: String { "\(version) (\(build))" }
}
