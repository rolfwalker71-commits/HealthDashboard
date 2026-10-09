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
    enum Event { case sample(SampleDTO), deleted(UUID), workout(WorkoutDTO), ecg(EcgRecordDTO) }
    var events: [Event] = []
    var workoutEvents: [Event] = []
    var ecgEvents: [Event] = []
    var summaries: [ActivitySummaryDTO] = []
    var routes: [UUID: [RoutePointDTO]] = [:]
    var today = Date(timeIntervalSince1970: 1_791_000_000) // 2026-10-03 (UTC)
    var withRoutes = true
    var fetchAnchors: [String?] = []
    var fetchedTypes: [String] = []
    var routeFetches: [UUID] = []
    var failNext: Error?
    let calendar: Calendar = {
        var c = Calendar(identifier: .gregorian)
        c.timeZone = TimeZone(identifier: "UTC")!
        return c
    }()

    init(samples: Int = 0) { events = (1...max(samples, 1)).prefix(samples).map { .sample(makeSample($0)) } }

    func append(_ e: [Event]) { events += e }
    func appendWorkouts(_ e: [Event]) { workoutEvents += e }
    func appendEcg(_ e: [Event]) { ecgEvents += e }
    func setSummaries(_ s: [ActivitySummaryDTO]) { summaries = s }
    func setRoute(_ id: UUID, _ points: [RoutePointDTO]) { routes[id] = points }
    func setToday(_ d: Date) { today = d }
    func setWithRoutes(_ v: Bool) { withRoutes = v }
    func setFailNext(_ e: Error?) { failNext = e }

    func supportedTypes(in catalog: Catalog) async -> [CatalogType] {
        catalog.importTypes.filter { withRoutes || $0.kind != "route" }
    }

    func fetchPage(type: CatalogType, anchor: String?, limit: Int) async throws -> SourcePage {
        fetchAnchors.append(anchor)
        fetchedTypes.append(type.id)
        if let e = failNext { failNext = nil; throw e }
        switch type.kind {
        case "workout": return page(workoutEvents, anchor, limit)
        case "ecg": return page(ecgEvents, anchor, limit)
        case "activity_summary":
            let all = summaries
            return try await ActivityPlanner.page(anchor: anchor, today: today, calendar: calendar) { from, to in
                all.filter { $0.day >= from && $0.day <= to }
            }
        default: return page(events, anchor, limit)
        }
    }

    private func page(_ list: [Event], _ anchor: String?, _ limit: Int) -> SourcePage {
        let start = anchor.flatMap(Int.init) ?? 0
        let end = min(start + limit, list.count)
        var page = SourcePage(newAnchor: String(end))
        for e in list[start..<end] {
            switch e {
            case .sample(let s): page.samples.append(s)
            case .workout(let w): page.workouts.append(w)
            case .ecg(let r): page.ecgRecords.append(r)
            case .deleted(let u): page.deletedUUIDs.append(u)
            }
        }
        return page
    }

    func fetchRoutePoints(workoutUUID: UUID) async throws -> [RoutePointDTO] {
        routeFetches.append(workoutUUID)
        return routes[workoutUUID] ?? []
    }
}

/// Server-Attrappe: idempotent über batch_id, Fehler skriptbar.
actor FakeAPI: SyncAPI {
    var received: [BatchRequest] = []
    var workoutBatches: [WorkoutBatchRequest] = []
    var activityBatches: [ActivityBatchRequest] = []
    var ecgBatches: [EcgBatchRequest] = []
    /// Erfolgreich angenommene Routen-Blöcke (Workout, Anfrage).
    var routeChunks: [(UUID, RouteChunkRequest)] = []
    /// Reihenfolge aller Aufrufe: "samples", "workouts", "route", "activity", "ecg".
    var calls: [String] = []
    var seen = Set<UUID>()
    var failures: [APIError] = []
    var routeFailures: [Int: APIError] = [:]
    var routeCalls = 0
    var alwaysDuplicate = false
    var remoteState: [ServerSyncState] = []
    var stateCalls = 0
    var errorReports: [String] = []

    func queueFailures(_ f: [APIError]) { failures = f }
    /// Der n-te Routen-Aufruf (ab 1) scheitert einmal.
    func failRouteCall(_ n: Int, with error: APIError = .offline("x")) { routeFailures[n] = error }
    func setAlwaysDuplicate(_ v: Bool) { alwaysDuplicate = v }
    func setRemoteState(_ s: [ServerSyncState]) { remoteState = s }

    private func respond(_ id: UUID, count: Int) throws -> BatchResponse {
        if !failures.isEmpty { throw failures.removeFirst() }
        let duplicate = alwaysDuplicate || !seen.insert(id).inserted
        return BatchResponse(batchID: id, duplicate: duplicate, received: count,
                             inserted: duplicate ? 0 : count, deleted: 0)
    }

    func postBatch(_ batch: BatchRequest) async throws -> BatchResponse {
        calls.append("samples")
        let r = try respond(batch.batchID, count: batch.samples.count)
        if !r.duplicate { received.append(batch) }
        return r
    }

    func postWorkouts(_ batch: WorkoutBatchRequest) async throws -> BatchResponse {
        calls.append("workouts")
        let r = try respond(batch.batchID, count: batch.workouts.count)
        if !r.duplicate { workoutBatches.append(batch) }
        return r
    }

    func postRouteChunk(workoutUUID: UUID, _ chunk: RouteChunkRequest) async throws -> RouteChunkResponse {
        calls.append("route")
        routeCalls += 1
        if let e = routeFailures.removeValue(forKey: routeCalls) { throw e }
        if !failures.isEmpty { throw failures.removeFirst() }
        routeChunks.append((workoutUUID, chunk))
        return RouteChunkResponse(pointCount: chunk.offset + chunk.points.count)
    }

    func postActivitySummaries(_ batch: ActivityBatchRequest) async throws -> BatchResponse {
        calls.append("activity")
        let r = try respond(batch.batchID, count: batch.summaries.count)
        if !r.duplicate { activityBatches.append(batch) }
        return r
    }

    func postEcg(_ batch: EcgBatchRequest) async throws -> BatchResponse {
        calls.append("ecg")
        let r = try respond(batch.batchID, count: batch.records.count)
        if !r.duplicate { ecgBatches.append(batch) }
        return r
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

// MARK: - Adapter-Katalog und Beispieldaten

func catalogType(_ id: String, kind: String, group: String, sync: SyncMode = .adapter, unit: String? = nil) -> CatalogType {
    CatalogType(id: id, kind: kind, group: group, unit: unit, aggregation: "none", sync: sync, sensitive: false,
                name: LocalizedName(de: id, en: id), note: nil)
}

let workoutType = catalogType(AdapterID.workout, kind: "workout", group: "workout")
let routeType = catalogType(AdapterID.route, kind: "route", group: "workout")
let ecgType = catalogType(AdapterID.ecg, kind: "ecg", group: "heart")
let activityType = catalogType(AdapterID.activitySummary, kind: "activity_summary", group: "activity")

func adapterCatalog() -> Catalog {
    Catalog(version: 1, note: nil, units: ["count/min"], types: [workoutType, routeType, ecgType, activityType])
}

func uuid(_ n: Int) -> UUID { UUID(uuidString: String(format: "00000000-0000-0000-0000-%012d", n))! }

func makeWorkout(_ n: Int) -> WorkoutDTO {
    let start = Date(timeIntervalSince1970: 1_700_000_000 + Double(n) * 7200)
    return WorkoutDTO(hkUUID: uuid(n), activityType: 37, activityName: "running", start: start,
                      end: start.addingTimeInterval(1800), durationS: 1800, distanceM: 5000)
}

func makeEcg(_ n: Int, voltages: Int = 3) -> EcgRecordDTO {
    EcgRecordDTO(hkUUID: uuid(1000 + n), start: Date(timeIntervalSince1970: 1_700_000_000 + Double(n) * 3600),
                 samplingFrequency: 510, classification: "sinusRhythm", averageHR: 62, symptoms: [],
                 voltagesUV: (0..<voltages).map { Double($0) })
}

func makeRoute(points: Int) -> [RoutePointDTO] {
    (0..<points).map {
        RoutePointDTO(t: Date(timeIntervalSince1970: 1_700_000_000 + Double($0)), lat: 47.0 + Double($0) * 1e-5, lon: 8.0)
    }
}

func makeSummary(_ day: String) -> ActivitySummaryDTO {
    ActivitySummaryDTO(day: day, activeEnergyKcal: 400, activeEnergyGoal: 500, exerciseMin: 30, exerciseGoal: 30,
                       standHours: 10, standGoal: 12)
}
