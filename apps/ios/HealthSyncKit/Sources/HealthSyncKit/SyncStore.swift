import Foundation

/// Zustand eines Datentyps (liegt komplett auf Platte).
public struct TypeState: Codable, Sendable, Equatable {
    /// Vom Server bestätigter Anker (base64). Nur nach erfolgreicher Antwort fortgeschrieben.
    public var confirmedAnchor: String?
    /// Anker bis zu dem Seiten bereits als Datei in der Warteschlange liegen.
    public var enqueuedAnchor: String?
    public var historyComplete = false
    public var syncedCount = 0
    public var deletedCount = 0
    public var lastSuccess: Date?
    public var lastError: String?
    public var lastErrorAt: Date?

    public init() {}
}

/// Globale Angaben zur Synchronisation.
public struct SyncMeta: Codable, Sendable, Equatable {
    public var lastSuccessAt: Date?
    public var lastError: String?
    public var lastErrorAt: Date?
    public var failedAttempts = 0
    public var consecutiveFailures = 0
    public var backoffUntil: Date?
    public var serverStateChecked = false
    public var nextSequence = 1

    public init() {}
}

/// Art der Nutzlast eines Batches.
public enum BatchKind: String, Codable, Sendable {
    case samples, workouts, activity, ecg

    /// Wie viele gelöschte UUIDs der Server je Anfrage annimmt.
    var maxDeletedPerBatch: Int { self == .ecg ? 500 : 5000 }

    public init(catalogKind: String) {
        switch catalogKind {
        case "workout": self = .workouts
        case "activity_summary": self = .activity
        case "ecg": self = .ecg
        default: self = .samples
        }
    }
}

/// Ein auf Platte gesicherter, noch nicht bestätigter Batch.
public struct PendingBatch: Codable, Sendable, Equatable {
    public var batchID: UUID
    public var dataType: String
    public var sequence: Int
    public var kind: BatchKind
    public var samples: [SampleDTO]
    public var workouts: [WorkoutDTO]
    public var summaries: [ActivitySummaryDTO]
    public var ecgRecords: [EcgRecordDTO]
    public var deletedUUIDs: [UUID]
    /// Ziel-Anker; wird erst nach Bestätigung zum `confirmedAnchor`.
    public var anchor: String?
    public var historyComplete: Bool
    /// Workouts: Server hat die Workouts, die Routen-Blöcke liegen als Dateien in der Warteschlange.
    public var routesPlanned: Bool
    public var createdAt: Date

    public init(
        batchID: UUID = UUID(), dataType: String, sequence: Int = 0, kind: BatchKind = .samples,
        samples: [SampleDTO] = [], workouts: [WorkoutDTO] = [], summaries: [ActivitySummaryDTO] = [],
        ecgRecords: [EcgRecordDTO] = [], deletedUUIDs: [UUID], anchor: String?, historyComplete: Bool,
        routesPlanned: Bool = false, createdAt: Date = Date()
    ) {
        self.batchID = batchID
        self.dataType = dataType
        self.sequence = sequence
        self.kind = kind
        self.samples = samples
        self.workouts = workouts
        self.summaries = summaries
        self.ecgRecords = ecgRecords
        self.deletedUUIDs = deletedUUIDs
        self.anchor = anchor
        self.historyComplete = historyComplete
        self.routesPlanned = routesPlanned
        self.createdAt = createdAt
    }

    enum CodingKeys: String, CodingKey {
        case batchID, dataType, sequence, kind, samples, workouts, summaries, ecgRecords
        case deletedUUIDs, anchor, historyComplete, routesPlanned, createdAt
    }

    /// Dateien aus Phase 2 kennen die neuen Felder nicht.
    public init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        batchID = try c.decode(UUID.self, forKey: .batchID)
        dataType = try c.decode(String.self, forKey: .dataType)
        sequence = try c.decode(Int.self, forKey: .sequence)
        kind = try c.decodeIfPresent(BatchKind.self, forKey: .kind) ?? .samples
        samples = try c.decodeIfPresent([SampleDTO].self, forKey: .samples) ?? []
        workouts = try c.decodeIfPresent([WorkoutDTO].self, forKey: .workouts) ?? []
        summaries = try c.decodeIfPresent([ActivitySummaryDTO].self, forKey: .summaries) ?? []
        ecgRecords = try c.decodeIfPresent([EcgRecordDTO].self, forKey: .ecgRecords) ?? []
        deletedUUIDs = try c.decodeIfPresent([UUID].self, forKey: .deletedUUIDs) ?? []
        anchor = try c.decodeIfPresent(String.self, forKey: .anchor)
        historyComplete = try c.decode(Bool.self, forKey: .historyComplete)
        routesPlanned = try c.decodeIfPresent(Bool.self, forKey: .routesPlanned) ?? false
        createdAt = try c.decode(Date.self, forKey: .createdAt)
    }

    /// Anzahl der übertragenen Einträge (ohne Löschungen).
    public var itemCount: Int {
        switch kind {
        case .samples: samples.count
        case .workouts: workouts.count
        case .activity: summaries.count
        case .ecg: ecgRecords.count
        }
    }

    public func request(deviceID: UUID) -> BatchRequest {
        BatchRequest(
            batchID: batchID, deviceID: deviceID, dataType: dataType, samples: samples,
            deletedUUIDs: deletedUUIDs, anchor: anchor, historyComplete: historyComplete
        )
    }

    public func workoutRequest(deviceID: UUID) -> WorkoutBatchRequest {
        WorkoutBatchRequest(
            batchID: batchID, deviceID: deviceID, workouts: workouts, deletedUUIDs: deletedUUIDs,
            anchor: anchor, historyComplete: historyComplete
        )
    }

    public func activityRequest(deviceID: UUID) -> ActivityBatchRequest {
        ActivityBatchRequest(
            batchID: batchID, deviceID: deviceID, summaries: summaries, anchor: anchor, historyComplete: historyComplete
        )
    }

    public func ecgRequest(deviceID: UUID) -> EcgBatchRequest {
        EcgBatchRequest(
            batchID: batchID, deviceID: deviceID, records: ecgRecords, deletedUUIDs: deletedUUIDs,
            anchor: anchor, historyComplete: historyComplete
        )
    }
}

/// Ein ausstehender Routen-Block eines Workouts (gehört zum Workout-Batch `batchID`).
public struct PendingRouteChunk: Codable, Sendable, Equatable {
    public var batchID: UUID
    /// Reihenfolge des Workout-Batches (für Dateinamen und Reihenfolge).
    public var batchSequence: Int
    public var workoutUUID: UUID
    /// Index des ersten Punkts dieses Blocks innerhalb der Route.
    public var offset: Int
    public var points: [RoutePointDTO]
    /// Letzter Block der Route: danach gilt die Route als hochgeladen.
    public var isLast: Bool

    public init(batchID: UUID, batchSequence: Int, workoutUUID: UUID, offset: Int, points: [RoutePointDTO], isLast: Bool) {
        self.batchID = batchID
        self.batchSequence = batchSequence
        self.workoutUUID = workoutUUID
        self.offset = offset
        self.points = points
        self.isLast = isLast
    }

    public func request(deviceID: UUID) -> RouteChunkRequest {
        RouteChunkRequest(deviceID: deviceID, offset: offset, points: points)
    }

    /// Teilt Punkte in Blöcke zu `size` (Server: bis 5000, hier 2000). Leere Route ergibt keine Blöcke.
    public static func chunks(
        for points: [RoutePointDTO], batchID: UUID, batchSequence: Int, workoutUUID: UUID, size: Int = 2000
    ) -> [PendingRouteChunk] {
        stride(from: 0, to: points.count, by: size).map { start in
            let end = min(start + size, points.count)
            return PendingRouteChunk(
                batchID: batchID, batchSequence: batchSequence, workoutUUID: workoutUUID, offset: start,
                points: Array(points[start..<end]), isLast: end == points.count
            )
        }
    }
}

public struct QueueInfo: Sendable, Equatable {
    public var batchCount = 0
    public var bytes: Int64 = 0
    public var batchesByType: [String: Int] = [:]
    public init() {}
}

private struct PersistedState: Codable {
    var meta = SyncMeta()
    var types: [String: TypeState] = [:]
}

/// Persistenter Synchronisationszustand: `state.json` plus je Typ ein Ordner mit Batch-Dateien.
public actor SyncStore {
    private let directory: URL
    private let queueDirectory: URL
    private var persisted: PersistedState
    private let now: @Sendable () -> Date

    public init(directory: URL, now: @escaping @Sendable () -> Date = { Date() }) throws {
        self.directory = directory
        self.queueDirectory = directory.appendingPathComponent("queue", isDirectory: true)
        self.now = now
        try FileManager.default.createDirectory(at: queueDirectory, withIntermediateDirectories: true)
        let file = directory.appendingPathComponent("state.json")
        if let data = try? Data(contentsOf: file) {
            if let state = try? JSONCoding.decoder().decode(PersistedState.self, from: data) {
                persisted = state
            } else {
                // Beschädigte Datei sichern statt überschreiben.
                try? FileManager.default.moveItem(at: file, to: directory.appendingPathComponent("state.corrupt.json"))
                persisted = PersistedState()
            }
        } else {
            persisted = PersistedState()
        }
    }

    /// Standardordner in Application Support.
    public static func defaultDirectory() throws -> URL {
        try FileManager.default
            .url(for: .applicationSupportDirectory, in: .userDomainMask, appropriateFor: nil, create: true)
            .appendingPathComponent("HealthSync", isDirectory: true)
    }

    // MARK: Lesen

    public func meta() -> SyncMeta { persisted.meta }
    public func state(for type: String) -> TypeState { persisted.types[type] ?? TypeState() }
    public func allStates() -> [String: TypeState] { persisted.types }

    public func totalSyncedCount() -> Int { persisted.types.values.reduce(0) { $0 + $1.syncedCount } }

    // MARK: Zustand ändern

    public func updateState(_ type: String, _ change: (inout TypeState) -> Void) throws {
        var s = persisted.types[type] ?? TypeState()
        change(&s)
        persisted.types[type] = s
        try save()
    }

    public func updateMeta(_ change: (inout SyncMeta) -> Void) throws {
        change(&persisted.meta)
        try save()
    }

    public func recordError(type: String?, message: String) throws {
        let date = now()
        if let type {
            var s = persisted.types[type] ?? TypeState()
            s.lastError = message
            s.lastErrorAt = date
            persisted.types[type] = s
        }
        persisted.meta.lastError = message
        persisted.meta.lastErrorAt = date
        persisted.meta.failedAttempts += 1
        try save()
    }

    /// Server-Stand übernehmen, wenn lokal noch nichts bekannt ist (Wiederaufnahme).
    public func adoptServerState(_ states: [ServerSyncState]) throws {
        for s in states {
            var local = persisted.types[s.dataType] ?? TypeState()
            guard local.confirmedAnchor == nil, local.enqueuedAnchor == nil else { continue }
            local.confirmedAnchor = s.anchor
            local.enqueuedAnchor = s.anchor
            local.historyComplete = local.historyComplete || s.historyComplete
            local.syncedCount = max(local.syncedCount, s.sampleCount)
            persisted.types[s.dataType] = local
        }
        persisted.meta.serverStateChecked = true
        try save()
    }

    // MARK: Warteschlange

    /// Legt den Batch als Datei ab und schreibt erst danach den `enqueuedAnchor` fort.
    public func enqueue(_ batch: PendingBatch) throws -> PendingBatch {
        var batch = batch
        batch.sequence = persisted.meta.nextSequence
        persisted.meta.nextSequence += 1
        let dir = typeDirectory(batch.dataType)
        try FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
        try write(JSONCoding.encoder().encode(batch), to: file(for: batch))
        if let anchor = batch.anchor {
            var s = persisted.types[batch.dataType] ?? TypeState()
            s.enqueuedAnchor = anchor
            persisted.types[batch.dataType] = s
        }
        try save()
        return batch
    }

    /// Ausstehende Batches eines Typs in Reihenfolge.
    public func pendingBatches(for type: String) -> [PendingBatch] {
        let dir = typeDirectory(type)
        let names = ((try? FileManager.default.contentsOfDirectory(atPath: dir.path)) ?? [])
            .filter { $0.hasSuffix(".json") }.sorted()
        let decoder = JSONCoding.decoder()
        return names.compactMap { name in
            (try? Data(contentsOf: dir.appendingPathComponent(name))).flatMap { try? decoder.decode(PendingBatch.self, from: $0) }
        }
    }

    /// Server hat den Batch verarbeitet: Anker bestätigen, danach Datei löschen.
    public func confirm(_ batch: PendingBatch) throws {
        var s = persisted.types[batch.dataType] ?? TypeState()
        let previousAnchor = s.confirmedAnchor
        if let anchor = batch.anchor { s.confirmedAnchor = anchor }
        s.historyComplete = s.historyComplete || batch.historyComplete
        s.syncedCount += countedItems(batch, previousAnchor: previousAnchor)
        s.deletedCount += batch.deletedUUIDs.count
        s.lastSuccess = now()
        s.lastError = nil
        s.lastErrorAt = nil
        persisted.types[batch.dataType] = s
        persisted.meta.lastSuccessAt = now()
        try save()
        try? FileManager.default.removeItem(at: file(for: batch))
    }

    /// Aktivitätstage werden bei jedem Lauf teilweise erneut gesendet; gezählt werden nur neue, vollständige Tage.
    private func countedItems(_ batch: PendingBatch, previousAnchor: String?) -> Int {
        guard batch.kind == .activity else { return batch.itemCount }
        guard let upper = batch.anchor else { return 0 }
        return batch.summaries.filter { day in
            day.day <= upper && (previousAnchor.map { day.day > $0 } ?? true)
        }.count
    }

    // MARK: Routen-Blöcke

    /// Merkt, dass die Routen-Blöcke des Workout-Batches als Dateien vorliegen (Workouts sind beim Server).
    public func markRoutesPlanned(_ batch: PendingBatch) throws -> PendingBatch {
        var batch = batch
        batch.routesPlanned = true
        try write(JSONCoding.encoder().encode(batch), to: file(for: batch))
        return batch
    }

    /// Legt einen Routen-Block ab. Der Dateiname ist deterministisch, Wiederholungen überschreiben sich.
    public func enqueueRouteChunk(_ chunk: PendingRouteChunk) throws {
        let dir = typeDirectory(AdapterID.route)
        try FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
        try write(JSONCoding.encoder().encode(chunk), to: file(for: chunk))
    }

    /// Ausstehende Routen-Blöcke eines Workout-Batches in Reihenfolge (Workout, Offset).
    public func pendingRouteChunks(forBatch batchID: UUID) -> [PendingRouteChunk] {
        let dir = typeDirectory(AdapterID.route)
        let names = ((try? FileManager.default.contentsOfDirectory(atPath: dir.path)) ?? [])
            .filter { $0.hasSuffix(".json") }.sorted()
        let decoder = JSONCoding.decoder()
        return names.compactMap { name in
            (try? Data(contentsOf: dir.appendingPathComponent(name))).flatMap { try? decoder.decode(PendingRouteChunk.self, from: $0) }
        }.filter { $0.batchID == batchID }
    }

    /// Server hat den Block: Datei löschen; mit dem letzten Block zählt die Route als hochgeladen.
    public func confirmRouteChunk(_ chunk: PendingRouteChunk) throws {
        if chunk.isLast {
            var s = persisted.types[AdapterID.route] ?? TypeState()
            s.syncedCount += 1
            s.lastSuccess = now()
            s.lastError = nil
            s.lastErrorAt = nil
            persisted.types[AdapterID.route] = s
            try save()
        }
        try? FileManager.default.removeItem(at: file(for: chunk))
    }

    public func queueInfo() -> QueueInfo {
        var info = QueueInfo()
        let fm = FileManager.default
        for typeDir in (try? fm.contentsOfDirectory(atPath: queueDirectory.path)) ?? [] {
            let dir = queueDirectory.appendingPathComponent(typeDir, isDirectory: true)
            for name in (try? fm.contentsOfDirectory(atPath: dir.path)) ?? [] where name.hasSuffix(".json") {
                info.batchCount += 1
                info.batchesByType[typeDir, default: 0] += 1
                let size = (try? fm.attributesOfItem(atPath: dir.appendingPathComponent(name).path)[.size] as? Int64) ?? nil
                info.bytes += size ?? 0
            }
        }
        return info
    }

    /// Verwirft die Warteschlange; Anker springen auf den bestätigten Stand zurück (kein Datenverlust).
    public func clearQueue() throws {
        try? FileManager.default.removeItem(at: queueDirectory)
        try FileManager.default.createDirectory(at: queueDirectory, withIntermediateDirectories: true)
        for (key, var state) in persisted.types {
            state.enqueuedAnchor = state.confirmedAnchor
            persisted.types[key] = state
        }
        try save()
    }

    /// Alles löschen (Abmeldung): Warteschlange, Anker und Zähler.
    public func resetAll() throws {
        try? FileManager.default.removeItem(at: queueDirectory)
        try FileManager.default.createDirectory(at: queueDirectory, withIntermediateDirectories: true)
        persisted = PersistedState()
        try save()
    }

    // MARK: Dateien

    private func typeDirectory(_ type: String) -> URL {
        queueDirectory.appendingPathComponent(type, isDirectory: true)
    }

    private func file(for batch: PendingBatch) -> URL {
        typeDirectory(batch.dataType)
            .appendingPathComponent(String(format: "%012d-%@.json", batch.sequence, batch.batchID.uuidString))
    }

    private func file(for chunk: PendingRouteChunk) -> URL {
        typeDirectory(AdapterID.route).appendingPathComponent(
            String(format: "%012d-%@-%09d.json", chunk.batchSequence, chunk.workoutUUID.uuidString, chunk.offset)
        )
    }

    private func save() throws {
        try write(JSONCoding.encoder().encode(persisted), to: directory.appendingPathComponent("state.json"))
    }

    private func write(_ data: Data, to url: URL) throws {
        #if os(iOS)
        try data.write(to: url, options: [.atomic, .completeFileProtectionUntilFirstUserAuthentication])
        #else
        try data.write(to: url, options: .atomic)
        #endif
    }
}
