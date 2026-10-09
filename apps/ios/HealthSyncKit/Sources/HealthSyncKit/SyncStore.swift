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

/// Ein auf Platte gesicherter, noch nicht bestätigter Batch.
public struct PendingBatch: Codable, Sendable, Equatable {
    public var batchID: UUID
    public var dataType: String
    public var sequence: Int
    public var samples: [SampleDTO]
    public var deletedUUIDs: [UUID]
    /// Ziel-Anker; wird erst nach Bestätigung zum `confirmedAnchor`.
    public var anchor: String?
    public var historyComplete: Bool
    public var createdAt: Date

    public init(
        batchID: UUID = UUID(), dataType: String, sequence: Int = 0, samples: [SampleDTO],
        deletedUUIDs: [UUID], anchor: String?, historyComplete: Bool, createdAt: Date = Date()
    ) {
        self.batchID = batchID
        self.dataType = dataType
        self.sequence = sequence
        self.samples = samples
        self.deletedUUIDs = deletedUUIDs
        self.anchor = anchor
        self.historyComplete = historyComplete
        self.createdAt = createdAt
    }

    public func request(deviceID: UUID) -> BatchRequest {
        BatchRequest(
            batchID: batchID, deviceID: deviceID, dataType: dataType, samples: samples,
            deletedUUIDs: deletedUUIDs, anchor: anchor, historyComplete: historyComplete
        )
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
        if let anchor = batch.anchor { s.confirmedAnchor = anchor }
        s.historyComplete = s.historyComplete || batch.historyComplete
        s.syncedCount += batch.samples.count
        s.deletedCount += batch.deletedUUIDs.count
        s.lastSuccess = now()
        s.lastError = nil
        s.lastErrorAt = nil
        persisted.types[batch.dataType] = s
        persisted.meta.lastSuccessAt = now()
        try save()
        try? FileManager.default.removeItem(at: file(for: batch))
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
