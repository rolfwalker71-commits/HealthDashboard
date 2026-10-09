import Foundation

public enum SyncTrigger: String, Sendable {
    case launch, foreground, network, manual, observer, background

    /// Diese Auslöser ignorieren die Backoff-Pause.
    var bypassesBackoff: Bool { self == .manual || self == .network }
}

public enum SyncOutcome: Sendable, Equatable {
    case completed
    case completedWithErrors(Int)
    case skippedBackoff
    case notAuthenticated
    case offline
    case cancelled
    /// Die Health-Datenbank ist gesperrt (iPhone gesperrt): kein Fehler, der nächste Auslöser versucht es erneut.
    case deferred
}

/// Momentaufnahme für die Oberfläche.
public struct SyncSnapshot: Sendable, Equatable {
    public var isRunning = false
    public var currentTypeID: String?
    public var lastOutcome: SyncOutcome?
    public var meta = SyncMeta()
    public var states: [String: TypeState] = [:]
    public var queue = QueueInfo()
    public var totalSynced = 0

    public init() {}
}

public actor SyncEngine {
    public static let defaultPageSize = 2000
    /// Kleine Batches für die schweren Adapter (Server erlaubt 200 Workouts, wir senden 25).
    public static let workoutsPerBatch = 25
    public static let ecgPerBatch = 10

    private let api: any SyncAPI
    private let store: SyncStore
    private let source: any HealthDataSource
    private let catalog: Catalog
    private let deviceID: @Sendable () -> UUID?
    private let pageSize: Int
    private let now: @Sendable () -> Date

    private var currentRun: Task<SyncOutcome, Never>?
    private var rerunRequested = false
    private var currentType: String?
    private var lastOutcome: SyncOutcome?
    private var changeHandler: (@Sendable () -> Void)?
    /// Routen werden nur geholt, wenn der Routen-Typ auf diesem Gerät abfragbar ist.
    private var routesSupported = false

    public init(
        api: any SyncAPI, store: SyncStore, source: any HealthDataSource, catalog: Catalog,
        deviceID: @escaping @Sendable () -> UUID?, pageSize: Int = SyncEngine.defaultPageSize,
        now: @escaping @Sendable () -> Date = { Date() }
    ) {
        self.api = api
        self.store = store
        self.source = source
        self.catalog = catalog
        self.deviceID = deviceID
        self.pageSize = pageSize
        self.now = now
    }

    public func setChangeHandler(_ handler: (@Sendable () -> Void)?) {
        changeHandler = handler
    }

    public func snapshot() async -> SyncSnapshot {
        var snap = SyncSnapshot()
        snap.isRunning = currentRun != nil
        snap.currentTypeID = currentType
        snap.lastOutcome = lastOutcome
        snap.meta = await store.meta()
        snap.states = await store.allStates()
        snap.queue = await store.queueInfo()
        snap.totalSynced = await store.totalSyncedCount()
        return snap
    }

    /// Startet eine Synchronisation. Läuft bereits eine, wartet der Aufrufer auf sie
    /// und es folgt höchstens ein weiterer Durchlauf (nie zwei gleichzeitig).
    @discardableResult
    public func run(trigger: SyncTrigger) async -> SyncOutcome {
        if let task = currentRun {
            rerunRequested = true
            return await withTaskCancellationHandler { await task.value } onCancel: { }
        }
        let task = Task { await self.runLoop(trigger) }
        currentRun = task
        return await withTaskCancellationHandler { await task.value } onCancel: { task.cancel() }
    }

    private func runLoop(_ trigger: SyncTrigger) async -> SyncOutcome {
        notify()
        var outcome = await performRun(trigger)
        while rerunRequested, !Task.isCancelled, outcome == .completed || outcome == .skippedBackoff {
            rerunRequested = false
            outcome = await performRun(trigger)
        }
        rerunRequested = false
        currentType = nil
        lastOutcome = outcome
        currentRun = nil
        notify()
        return outcome
    }

    private func notify() { changeHandler?() }

    // MARK: Durchlauf

    private func performRun(_ trigger: SyncTrigger) async -> SyncOutcome {
        guard let deviceID = deviceID() else { return .notAuthenticated }
        let meta = await store.meta()
        if !trigger.bypassesBackoff, let until = meta.backoffUntil, now() < until { return .skippedBackoff }

        let available = await source.supportedTypes(in: catalog)
        routesSupported = available.contains { $0.id == AdapterID.route }
        // Routen laufen als Teil der Workouts und haben keinen eigenen Durchlauf.
        let types = available.filter { $0.kind != "route" }
        var failures = 0
        var outcome = SyncOutcome.completed
        do {
            try await adoptServerStateIfNeeded(deviceID: deviceID, types: types)
            for type in types {
                try Task.checkCancellation()
                currentType = type.id
                notify()
                do {
                    try await syncType(type, deviceID: deviceID)
                } catch let error as APIError where error == .unauthorized || error.isOffline {
                    throw error
                } catch is CancellationError {
                    throw CancellationError()
                } catch where Self.isDatabaseLocked(error) {
                    throw DatabaseLocked()
                } catch {
                    failures += 1
                    let message = Self.message(for: error)
                    try? await store.recordError(type: type.id, message: message)
                    await api.reportError(deviceID: deviceID, dataType: type.id, message: message)
                }
            }
        } catch is CancellationError {
            outcome = .cancelled
        } catch is DatabaseLocked {
            outcome = .deferred
        } catch APIError.unauthorized {
            try? await store.recordError(type: nil, message: "unauthorized")
            outcome = .notAuthenticated
        } catch let error as APIError {
            try? await store.recordError(type: currentType, message: error.technicalMessage)
            outcome = .offline
        } catch {
            outcome = .offline
        }
        if outcome == .completed, failures > 0 { outcome = .completedWithErrors(failures) }
        await finishRun(outcome)
        return outcome
    }

    private func finishRun(_ outcome: SyncOutcome) async {
        let date = now()
        switch outcome {
        case .completed:
            try? await store.updateMeta {
                $0.lastSuccessAt = date
                $0.consecutiveFailures = 0
                $0.backoffUntil = nil
            }
        case .completedWithErrors, .offline:
            try? await store.updateMeta {
                $0.consecutiveFailures += 1
                let seconds = min(60.0 * pow(2.0, Double(min($0.consecutiveFailures - 1, 6))), 3600)
                $0.backoffUntil = date.addingTimeInterval(seconds)
            }
        case .cancelled, .notAuthenticated, .skippedBackoff, .deferred:
            break
        }
    }

    private func adoptServerStateIfNeeded(deviceID: UUID, types: [CatalogType]) async throws {
        let meta = await store.meta()
        guard !meta.serverStateChecked else { return }
        let states = await store.allStates()
        let allKnown = types.allSatisfy { states[$0.id]?.enqueuedAnchor != nil }
        if allKnown && !types.isEmpty { return }
        let remote = try await api.syncState(deviceID: deviceID)
        try await store.adoptServerState(remote)
    }

    // MARK: Ein Datentyp

    private func syncType(_ type: CatalogType, deviceID: UUID) async throws {
        try await sendPending(type, deviceID: deviceID)
        while true {
            try Task.checkCancellation()
            let state = await store.state(for: type.id)
            let limit = pageLimit(for: type)
            let page = try await source.fetchPage(
                type: type, anchor: state.enqueuedAnchor ?? state.confirmedAnchor, limit: limit
            )
            let count = page.itemCount
            // Nur wenn die Seite nicht voll ist, ist der Rückstand abgearbeitet.
            // Quellen ohne Anchored-Query (Aktivität) sagen selbst, ob weitere Blöcke folgen.
            let reachedEnd = page.hasMore.map { !$0 } ?? (count < limit)
            let completesHistory = !state.historyComplete && reachedEnd
            if count == 0 && !completesHistory && page.hasMore != true { return }

            let kind = BatchKind(catalogKind: type.kind)
            for batch in Self.batches(for: type.id, kind: kind, page: page, completesHistory: completesHistory) {
                _ = try await store.enqueue(batch)
            }
            try await sendPending(type, deviceID: deviceID)
            if reachedEnd { return }
        }
    }

    /// Teilt eine Seite in Batches (Server erlaubt höchstens 5000 Einträge je Liste).
    /// Nur der letzte Batch trägt Anker und `history_complete`.
    static func batches(
        for type: String, kind: BatchKind = .samples, page: SourcePage, completesHistory: Bool
    ) -> [PendingBatch] {
        let size = kind.maxDeletedPerBatch
        let deleted = stride(from: 0, to: page.deletedUUIDs.count, by: size).map {
            Array(page.deletedUUIDs[$0..<min($0 + size, page.deletedUUIDs.count)])
        }
        let chunks = deleted.isEmpty ? [[UUID]()] : deleted
        return chunks.enumerated().map { index, uuids in
            let isLast = index == chunks.count - 1
            let first = index == 0
            return PendingBatch(
                dataType: type, kind: kind,
                samples: first ? page.samples : [], workouts: first ? page.workouts : [],
                summaries: first ? page.summaries : [], ecgRecords: first ? page.ecgRecords : [],
                deletedUUIDs: uuids, anchor: isLast ? page.newAnchor : nil,
                historyComplete: isLast && completesHistory
            )
        }
    }

    private func pageLimit(for type: CatalogType) -> Int {
        switch BatchKind(catalogKind: type.kind) {
        case .workouts: min(pageSize, Self.workoutsPerBatch)
        case .ecg: min(pageSize, Self.ecgPerBatch)
        case .samples, .activity: pageSize
        }
    }

    private func sendPending(_ type: CatalogType, deviceID: UUID) async throws {
        for batch in await store.pendingBatches(for: type.id) {
            try Task.checkCancellation()
            // `duplicate: true` heisst: Server hatte den Batch schon. Das gilt als Erfolg.
            switch batch.kind {
            case .samples:
                _ = try await api.postBatch(batch.request(deviceID: deviceID))
            case .workouts:
                try await sendWorkoutBatch(batch, deviceID: deviceID)
            case .activity:
                _ = try await api.postActivitySummaries(batch.activityRequest(deviceID: deviceID))
            case .ecg:
                _ = try await api.postEcg(batch.ecgRequest(deviceID: deviceID))
            }
            try await store.confirm(batch)
            notify()
        }
    }

    // MARK: Workouts und Routen

    /// Workouts senden, Routen-Blöcke als Dateien sichern und hochladen. Der Anker des Batches
    /// wird erst bestätigt (durch den Aufrufer), wenn auch alle Routen angekommen sind.
    private func sendWorkoutBatch(_ pending: PendingBatch, deviceID: UUID) async throws {
        var batch = pending
        if !batch.routesPlanned {
            _ = try await api.postWorkouts(batch.workoutRequest(deviceID: deviceID))
            if routesSupported { try await planRoutes(for: batch) }
            batch = try await store.markRoutesPlanned(batch)
        }
        do {
            for chunk in await store.pendingRouteChunks(forBatch: batch.batchID) {
                try Task.checkCancellation()
                _ = try await api.postRouteChunk(workoutUUID: chunk.workoutUUID, chunk.request(deviceID: deviceID))
                try await store.confirmRouteChunk(chunk)
                notify()
            }
        } catch let error where !(error is CancellationError) {
            try? await store.recordError(type: AdapterID.route, message: Self.message(for: error))
            throw error
        }
        if routesSupported {
            let complete = batch.historyComplete
            let date = now()
            try? await store.updateState(AdapterID.route) {
                $0.historyComplete = $0.historyComplete || complete
                $0.lastSuccess = $0.lastSuccess ?? date
            }
        }
    }

    /// Liest die Route jedes Workouts und legt sie in Blöcken zu 2000 Punkten ab.
    private func planRoutes(for batch: PendingBatch) async throws {
        for workout in batch.workouts {
            try Task.checkCancellation()
            let points = try await source.fetchRoutePoints(workoutUUID: workout.hkUUID)
            let chunks = PendingRouteChunk.chunks(
                for: points, batchID: batch.batchID, batchSequence: batch.sequence, workoutUUID: workout.hkUUID
            )
            for chunk in chunks { try await store.enqueueRouteChunk(chunk) }
        }
    }

    /// Technische Meldung ohne Nutzdaten.
    private struct DatabaseLocked: Error {}

    /// `HKError.errorDatabaseInaccessible` (6): Health ist bei gesperrtem Gerät nicht lesbar.
    static func isDatabaseLocked(_ error: Error) -> Bool {
        let ns = error as NSError
        return ns.domain == "com.apple.healthkit" && ns.code == 6
    }

    private static func message(for error: Error) -> String {
        if let api = error as? APIError { return "upload: \(api.technicalMessage)" }
        let ns = error as NSError
        return "healthkit: \(ns.domain) \(ns.code)"
    }
}
