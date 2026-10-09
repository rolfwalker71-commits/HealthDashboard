import Foundation
@testable import HealthSyncKit

func makeSample(_ n: Int, type: String = "HKQuantityTypeIdentifierHeartRate") -> SampleDTO {
    let id = UUID(uuidString: String(format: "00000000-0000-0000-0000-%012d", n))!
    let start = Date(timeIntervalSince1970: 1_700_000_000 + Double(n) * 60)
    return SampleDTO(hkUUID: id, start: start, end: start.addingTimeInterval(1), value: Double(n), unit: "count/min")
}

func tempDirectory() -> URL {
    FileManager.default.temporaryDirectory.appendingPathComponent("hs-test-\(UUID().uuidString)", isDirectory: true)
}

let heartRate = CatalogType(
    id: "HKQuantityTypeIdentifierHeartRate", kind: "quantity", group: "heart", unit: "count/min",
    aggregation: "avg", sync: .sync, sensitive: false,
    name: LocalizedName(de: "Herzfrequenz", en: "Heart rate"), note: nil
)

extension CatalogType {
    init(id: String, kind: String, group: String, unit: String?, aggregation: String, sync: SyncMode,
         sensitive: Bool, name: LocalizedName, note: String?) {
        self = try! JSONDecoder().decode(CatalogType.self, from: JSONSerialization.data(withJSONObject: [
            "id": id, "kind": kind, "group": group, "unit": unit as Any, "aggregation": aggregation,
            "sync": sync.rawValue, "sensitive": sensitive, "name": ["de": name.de, "en": name.en],
        ].compactMapValues { $0 is NSNull ? nil : $0 }))
    }
}

func testCatalog() -> Catalog {
    Catalog(version: 1, note: nil, units: ["count/min"], types: [heartRate])
}

extension Catalog {
    init(version: Int, note: String?, units: [String], types: [CatalogType]) {
        let enc = JSONEncoder()
        let data = try! enc.encode(Wire(version: version, note: note, units: units, types: types))
        self = try! Catalog.decode(from: data)
    }
    private struct Wire: Codable { let version: Int; let note: String?; let units: [String]; let types: [CatalogType] }
}

/// Quelle mit Ereignisliste je Typ; Anker ist der Index als Text.
actor FakeSource: HealthDataSource {
    enum Event { case sample(SampleDTO), deleted(UUID) }
    var events: [Event] = []
    var fetchAnchors: [String?] = []
    var failNext: Error?

    init(samples: Int = 0) { events = (1...max(samples, 1)).prefix(samples).map { .sample(makeSample($0)) } }

    func append(_ e: [Event]) { events += e }
    func setFailNext(_ e: Error?) { failNext = e }

    func supportedTypes(in catalog: Catalog) async -> [CatalogType] { catalog.syncTypes }

    func fetchPage(type: CatalogType, anchor: String?, limit: Int) async throws -> SourcePage {
        fetchAnchors.append(anchor)
        if let e = failNext { failNext = nil; throw e }
        let start = anchor.flatMap(Int.init) ?? 0
        let end = min(start + limit, events.count)
        var page = SourcePage(newAnchor: String(end))
        for e in events[start..<end] {
            switch e {
            case .sample(let s): page.samples.append(s)
            case .deleted(let u): page.deletedUUIDs.append(u)
            }
        }
        return page
    }
}

/// Server-Attrappe: idempotent über batch_id, Fehler skriptbar.
actor FakeAPI: SyncAPI {
    var received: [BatchRequest] = []
    var seen = Set<UUID>()
    var failures: [APIError] = []
    var alwaysDuplicate = false
    var remoteState: [ServerSyncState] = []
    var stateCalls = 0
    var errorReports: [String] = []

    func queueFailures(_ f: [APIError]) { failures = f }
    func setAlwaysDuplicate(_ v: Bool) { alwaysDuplicate = v }
    func setRemoteState(_ s: [ServerSyncState]) { remoteState = s }

    func postBatch(_ batch: BatchRequest) async throws -> BatchResponse {
        if !failures.isEmpty { throw failures.removeFirst() }
        let duplicate = alwaysDuplicate || !seen.insert(batch.batchID).inserted
        if !duplicate { received.append(batch) }
        return BatchResponse(batchID: batch.batchID, duplicate: duplicate, received: batch.samples.count,
                             inserted: duplicate ? 0 : batch.samples.count, deleted: 0)
    }

    func syncState(deviceID: UUID) async throws -> [ServerSyncState] {
        stateCalls += 1
        return remoteState
    }

    func reportError(deviceID: UUID?, dataType: String?, message: String) async {
        errorReports.append(message)
    }

    var allSampleIDs: [UUID] { received.flatMap { $0.samples.map(\.hkUUID) } }
}
