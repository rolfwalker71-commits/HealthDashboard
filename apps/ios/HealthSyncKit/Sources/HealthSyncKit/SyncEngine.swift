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

        let types = await source.supportedTypes(in: catalog)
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
                } catch {
                    failures += 1
                    let message = Self.message(for: error)
                    try? await store.recordError(type: type.id, message: message)
                    await api.reportError(deviceID: deviceID, dataType: type.id, message: message)
                }
            }
        } catch is CancellationError {
            outcome = .cancelled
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
        case .cancelled, .notAuthenticated, .skippedBackoff:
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
            let page = try await source.fetchPage(
                type: type, anchor: state.enqueuedAnchor ?? state.confirmedAnchor, limit: pageSize
            )
            let count = page.itemCount
            // Nur wenn die Seite nicht voll ist, ist der Rückstand abgearbeitet.
            let reachedEnd = count < pageSize
            let completesHistory = !state.historyComplete && reachedEnd
            if count == 0 && !completesHistory { return }

            for batch in Self.batches(for: type.id, page: page, completesHistory: completesHistory) {
                _ = try await store.enqueue(batch)
            }
            try await sendPending(type, deviceID: deviceID)
            if reachedEnd { return }
        }
    }

    /// Teilt eine Seite in Batches (Server erlaubt höchstens 5000 Einträge je Liste).
    /// Nur der letzte Batch trägt Anker und `history_complete`.
    static func batches(for type: String, page: SourcePage, completesHistory: Bool) -> [PendingBatch] {
        let deleted = stride(from: 0, to: page.deletedUUIDs.count, by: 5000).map {
            Array(page.deletedUUIDs[$0..<min($0 + 5000, page.deletedUUIDs.count)])
        }
        let chunks = deleted.isEmpty ? [[UUID]()] : deleted
        return chunks.enumerated().map { index, uuids in
            let isLast = index == chunks.count - 1
            return PendingBatch(
                dataType: type, samples: index == 0 ? page.samples : [], deletedUUIDs: uuids,
                anchor: isLast ? page.newAnchor : nil, historyComplete: isLast && completesHistory
            )
        }
    }

    private func sendPending(_ type: CatalogType, deviceID: UUID) async throws {
        for batch in await store.pendingBatches(for: type.id) {
            try Task.checkCancellation()
            // `duplicate: true` heisst: Server hatte den Batch schon. Das gilt als Erfolg.
            _ = try await api.postBatch(batch.request(deviceID: deviceID))
            try await store.confirm(batch)
            notify()
        }
    }

    /// Technische Meldung ohne Nutzdaten.
    private static func message(for error: Error) -> String {
        if let api = error as? APIError { return "upload: \(api.technicalMessage)" }
        let ns = error as NSError
        return "healthkit: \(ns.domain) \(ns.code)"
    }
}
