import Foundation
import Testing
@testable import HealthSyncKit

// MARK: - Wire-Format

@Suite("Adapter-DTOs")
struct AdapterDTOTests {
    func json<T: Encodable>(_ value: T) throws -> [String: Any] {
        try #require(JSONSerialization.jsonObject(with: JSONCoding.encoder().encode(value)) as? [String: Any])
    }

    @Test func workoutBatchUsesServerKeys() throws {
        var w = makeWorkout(1)
        w.energyKcal = 300; w.elevationGainM = 55; w.avgHR = 140; w.maxHR = 171; w.indoor = false
        w.sourceName = "Watch"; w.sourceDevice = "Apple Watch"
        w.metadata = ["HKWeatherTemperature": .double(12.5), "x": .bool(true)]
        w.statistics = [StatisticDTO(type: "HKQuantityTypeIdentifierHeartRate", avg: 140, min: 90, max: 171, unit: "count/min")]
        let request = WorkoutBatchRequest(batchID: uuid(7), deviceID: uuid(8), workouts: [w], deletedUUIDs: [uuid(9)],
                                          anchor: "AAA", historyComplete: true)
        let top = try json(request)
        #expect(Set(top.keys) == ["batch_id", "device_id", "workouts", "deleted_uuids", "anchor", "history_complete"])
        let item = try #require((top["workouts"] as? [[String: Any]])?.first)
        #expect(Set(item.keys) == ["hk_uuid", "activity_type", "activity_name", "start", "end", "duration_s", "distance_m",
                                   "energy_kcal", "elevation_gain_m", "avg_hr", "max_hr", "indoor", "source_name",
                                   "source_device", "metadata", "statistics"])
        #expect(item["activity_type"] as? Int == 37)
        #expect(item["start"] as? String == "2023-11-15T00:13:20.000Z")
        let stat = try #require((item["statistics"] as? [[String: Any]])?.first)
        #expect(Set(stat.keys) == ["type", "avg", "min", "max", "unit"])
        #expect(top["history_complete"] as? Bool == true)
    }

    @Test func optionalWorkoutFieldsAreOmitted() throws {
        let item = try json(makeWorkout(1))
        #expect(Set(item.keys) == ["hk_uuid", "activity_type", "activity_name", "start", "end", "duration_s", "distance_m", "statistics"])
    }

    @Test func routeChunkUsesServerKeys() throws {
        let p = RoutePointDTO(t: Date(timeIntervalSince1970: 0), lat: 47.1, lon: 8.2, alt: 400, hAcc: 5, vAcc: 3, speed: 2.5, course: 90)
        let chunk = try json(RouteChunkRequest(deviceID: uuid(1), offset: 2000, points: [p]))
        #expect(Set(chunk.keys) == ["device_id", "offset", "points"])
        #expect(chunk["offset"] as? Int == 2000)
        let point = try #require((chunk["points"] as? [[String: Any]])?.first)
        #expect(Set(point.keys) == ["t", "lat", "lon", "alt", "h_acc", "v_acc", "speed", "course"])
        #expect(point["t"] as? String == "1970-01-01T00:00:00.000Z")
    }

    @Test func activityBatchUsesServerKeys() throws {
        let top = try json(ActivityBatchRequest(batchID: uuid(1), deviceID: uuid(2), summaries: [makeSummary("2026-10-01")],
                                                anchor: "2026-10-01", historyComplete: false))
        #expect(Set(top.keys) == ["batch_id", "device_id", "summaries", "anchor", "history_complete"])
        let day = try #require((top["summaries"] as? [[String: Any]])?.first)
        #expect(Set(day.keys) == ["day", "active_energy_kcal", "active_energy_goal", "exercise_min", "exercise_goal",
                                  "stand_hours", "stand_goal"])
        #expect(day["day"] as? String == "2026-10-01")
    }

    @Test func ecgBatchUsesServerKeys() throws {
        var r = makeEcg(1)
        r.symptoms = ["Palpitations"]
        let top = try json(EcgBatchRequest(batchID: uuid(1), deviceID: uuid(2), records: [r], deletedUUIDs: [], anchor: nil,
                                           historyComplete: false))
        #expect(Set(top.keys) == ["batch_id", "device_id", "records", "deleted_uuids", "history_complete"])
        let rec = try #require((top["records"] as? [[String: Any]])?.first)
        #expect(Set(rec.keys) == ["hk_uuid", "start", "sampling_frequency", "classification", "average_hr", "symptoms", "voltages_uv"])
        #expect(rec["voltages_uv"] as? [Double] == [0, 1, 2])
    }

    @Test func tooManyVoltagesAreDroppedNotTruncated() {
        #expect(EcgRecordDTO.limited(voltages: Array(repeating: 1, count: 40_000))?.count == 40_000)
        #expect(EcgRecordDTO.limited(voltages: Array(repeating: 1, count: 40_001)) == nil)
    }

    @Test func routeChunksCoverAllPointsWithOffsets() {
        let chunks = PendingRouteChunk.chunks(for: makeRoute(points: 4500), batchID: uuid(1), batchSequence: 1, workoutUUID: uuid(2))
        #expect(chunks.map(\.offset) == [0, 2000, 4000])
        #expect(chunks.map(\.points.count) == [2000, 2000, 500])
        #expect(chunks.map(\.isLast) == [false, false, true])
        #expect(PendingRouteChunk.chunks(for: [], batchID: uuid(1), batchSequence: 1, workoutUUID: uuid(2)).isEmpty)
        let exact = PendingRouteChunk.chunks(for: makeRoute(points: 2000), batchID: uuid(1), batchSequence: 1, workoutUUID: uuid(2))
        #expect(exact.count == 1 && exact[0].isLast)
    }

    @Test func phase2QueueFilesStillDecode() throws {
        let old = """
        {"batchID":"\(uuid(1).uuidString)","dataType":"T","sequence":3,"samples":[],"deletedUUIDs":[],
         "anchor":"9","historyComplete":false,"createdAt":"2026-10-01T10:00:00.000Z"}
        """
        let batch = try JSONCoding.decoder().decode(PendingBatch.self, from: Data(old.utf8))
        #expect(batch.kind == .samples && batch.workouts.isEmpty && !batch.routesPlanned)
    }
}

// MARK: - Aktivitätszusammenfassungen: Bereichslogik

@Suite("Aktivitätsbereiche")
struct ActivityPlannerTests {
    let cal: Calendar = {
        var c = Calendar(identifier: .gregorian)
        c.timeZone = TimeZone(identifier: "Europe/Zurich")!
        return c
    }()

    func date(_ y: Int, _ m: Int, _ d: Int, hour: Int = 15) -> Date {
        cal.date(from: DateComponents(year: y, month: m, day: d, hour: hour))!
    }

    @Test func firstRunStartsAt2014InBlocksOf31Days() {
        let r = ActivityPlanner.next(anchor: nil, today: date(2026, 10, 9), calendar: cal)
        #expect(r.from == "2014-01-01" && r.to == "2014-01-31")
        #expect(r.hasMore && r.anchorAfter == "2014-01-31")
    }

    @Test func nextBlockOverlapsSevenDaysAndAlwaysProgresses() {
        var anchor: String? = nil
        var steps = 0
        var last: ActivityRange?
        repeat {
            let r = ActivityPlanner.next(anchor: anchor, today: date(2026, 10, 9), calendar: cal)
            if let anchor { #expect(r.anchorAfter > anchor) }
            last = r
            anchor = r.anchorAfter
            steps += 1
        } while last?.hasMore == true && steps < 1000
        #expect(steps < 1000)
        #expect(last?.to == "2026-10-09")
        #expect(last?.anchorAfter == "2026-10-08") // heute ist unvollständig
    }

    @Test func steadyStateReadsFromAnchorMinus7DaysUntilToday() {
        let r = ActivityPlanner.next(anchor: "2026-10-08", today: date(2026, 10, 9), calendar: cal)
        #expect(r.from == "2026-10-01" && r.to == "2026-10-09")
        #expect(!r.hasMore && r.anchorAfter == "2026-10-08")
    }

    @Test func anchorNeverMovesBackward() {
        let r = ActivityPlanner.next(anchor: "2026-10-08", today: date(2026, 10, 8), calendar: cal)
        #expect(r.anchorAfter == "2026-10-08")
    }

    @Test func rangeAcrossYearBoundaryAndLeapDay() {
        let r = ActivityPlanner.next(anchor: "2024-03-05", today: date(2026, 1, 1), calendar: cal)
        #expect(r.from == "2024-02-27") // 2024 ist ein Schaltjahr
        #expect(r.to == "2024-03-28")
        let y = ActivityPlanner.next(anchor: "2025-12-31", today: date(2026, 1, 2), calendar: cal)
        #expect(y.from == "2025-12-24" && y.to == "2026-01-02" && y.anchorAfter == "2026-01-01")
    }

    @Test func dayStringUsesLocalCalendarDay() {
        // 00:30 lokal ist noch der Vortag in UTC: der Kalendertag zählt lokal.
        let late = date(2026, 10, 9, hour: 0)
        #expect(ActivityPlanner.format(late, cal) == "2026-10-09")
    }

    @Test func pageSkipsEmptyBlocksAndStopsAtFirstData() async throws {
        let data = [makeSummary("2014-02-10")]
        let page = try await ActivityPlanner.page(anchor: nil, today: date(2026, 10, 9), calendar: cal) { from, to in
            data.filter { $0.day >= from && $0.day <= to }
        }
        #expect(page.summaries.map(\.day) == ["2014-02-10"])
        #expect(page.hasMore == true)
        #expect((page.newAnchor ?? "") >= "2014-02-10")
    }

    @Test func pageWithoutAnyDataEndsAtYesterday() async throws {
        let page = try await ActivityPlanner.page(anchor: nil, today: date(2026, 10, 9), calendar: cal) { _, _ in [] }
        #expect(page.summaries.isEmpty && page.hasMore == false && page.newAnchor == "2026-10-08")
    }
}

// MARK: - Pipeline mit Adaptern

@Suite("Adapter-Pipeline")
struct AdapterPipelineTests {
    let device = UUID()
    let workoutOnly = [workoutType, routeType]

    func make(
        pageSize: Int = 2000, dir: URL = tempDirectory(), api: FakeAPI = FakeAPI(), source: FakeSource = FakeSource(),
        types: [CatalogType]? = nil
    ) throws -> (SyncEngine, SyncStore, FakeAPI, FakeSource, URL) {
        let store = try SyncStore(directory: dir)
        let device = self.device
        let catalog = types.map { Catalog(version: 1, note: nil, units: [], types: $0) } ?? adapterCatalog()
        let engine = SyncEngine(api: api, store: store, source: source, catalog: catalog,
                                deviceID: { device }, pageSize: pageSize)
        return (engine, store, api, source, dir)
    }

    // Workouts

    @Test func workoutsGoInSmallBatchesWithAnchorOnEach() async throws {
        let source = FakeSource()
        await source.appendWorkouts((1...30).map { .workout(makeWorkout($0)) })
        let (engine, store, api, _, _) = try make(source: source, types: workoutOnly)
        #expect(await engine.run(trigger: .manual) == .completed)
        let batches = await api.workoutBatches
        #expect(batches.map(\.workouts.count) == [25, 5])
        #expect(batches.map(\.anchor) == ["25", "30"])
        #expect(batches.map(\.historyComplete) == [false, true])
        let s = await store.state(for: AdapterID.workout)
        #expect(s.confirmedAnchor == "30" && s.syncedCount == 30 && s.historyComplete)
        #expect(await store.queueInfo().batchCount == 0)
    }

    @Test func workoutDeletionsAreSent() async throws {
        let source = FakeSource()
        let gone = uuid(99)
        await source.appendWorkouts([.workout(makeWorkout(1)), .deleted(gone)])
        let (engine, store, api, _, _) = try make(source: source, types: workoutOnly)
        _ = await engine.run(trigger: .manual)
        #expect(await api.workoutBatches.first?.deletedUUIDs == [gone])
        #expect(await store.state(for: AdapterID.workout).deletedCount == 1)
    }

    @Test func workoutsWithoutRoutesNeedNoRouteCalls() async throws {
        let source = FakeSource()
        await source.appendWorkouts([.workout(makeWorkout(1))])
        let (engine, store, api, _, _) = try make(source: source, types: workoutOnly)
        _ = await engine.run(trigger: .manual)
        #expect(await api.routeChunks.isEmpty)
        #expect(await store.state(for: AdapterID.workout).confirmedAnchor == "1")
        #expect(await store.state(for: AdapterID.route).syncedCount == 0)
    }

    // Routen

    @Test func routeIsUploadedInChunksAfterTheWorkoutBatch() async throws {
        let source = FakeSource()
        await source.appendWorkouts([.workout(makeWorkout(1)), .workout(makeWorkout(2))])
        await source.setRoute(uuid(1), makeRoute(points: 4500))
        await source.setRoute(uuid(2), makeRoute(points: 10))
        let (engine, store, api, _, _) = try make(source: source, types: workoutOnly)
        #expect(await engine.run(trigger: .manual) == .completed)

        #expect(await api.calls == ["workouts", "route", "route", "route", "route"])
        let chunks = await api.routeChunks
        #expect(chunks.map(\.0) == [uuid(1), uuid(1), uuid(1), uuid(2)])
        #expect(chunks.map(\.1.offset) == [0, 2000, 4000, 0])
        #expect(chunks.map(\.1.points.count) == [2000, 2000, 500, 10])
        #expect(chunks.allSatisfy { $0.1.deviceID == device })
        // Punkte lückenlos und in Reihenfolge
        let all = chunks.filter { $0.0 == uuid(1) }.flatMap(\.1.points)
        #expect(all == makeRoute(points: 4500))

        let route = await store.state(for: AdapterID.route)
        #expect(route.syncedCount == 2 && route.historyComplete && route.lastError == nil)
        let workout = await store.state(for: AdapterID.workout)
        #expect(workout.confirmedAnchor == "2" && workout.syncedCount == 2)
        #expect(await store.queueInfo().batchCount == 0)
    }

    @Test func anchorStaysUnconfirmedUntilRoutesAreUploadedAndResumeContinuesAtTheFailedChunk() async throws {
        let dir = tempDirectory()
        let source = FakeSource()
        await source.appendWorkouts([.workout(makeWorkout(1))])
        await source.setRoute(uuid(1), makeRoute(points: 4500))
        let api = FakeAPI()
        await api.failRouteCall(2) // Block 2 (Offset 2000) scheitert
        let (engine, store, _, _, _) = try make(dir: dir, api: api, source: source, types: workoutOnly)

        #expect(await engine.run(trigger: .manual) == .offline)
        var s = await store.state(for: AdapterID.workout)
        #expect(s.confirmedAnchor == nil, "Anker darf ohne vollständige Routen nicht bestätigt sein")
        #expect(s.enqueuedAnchor == "1")
        #expect(await api.routeChunks.map(\.1.offset) == [0])
        // Batch-Datei und zwei ausstehende Routen-Blöcke bleiben liegen
        let info = await store.queueInfo()
        #expect(info.batchesByType[AdapterID.workout] == 1 && info.batchesByType[AdapterID.route] == 2)
        #expect(await store.state(for: AdapterID.route).syncedCount == 0)

        // "Neustart": neuer Store und neue Engine auf demselben Ordner
        let store2 = try SyncStore(directory: dir)
        let engine2 = SyncEngine(api: api, store: store2, source: source, catalog: Catalog(version: 1, note: nil, units: [], types: workoutOnly),
                                 deviceID: { [device] in device }, pageSize: 2000)
        #expect(await engine2.run(trigger: .manual) == .completed)
        #expect(await api.routeChunks.map(\.1.offset) == [0, 2000, 4000])
        #expect(await api.workoutBatches.count == 1, "Workouts werden nicht erneut gesendet")
        #expect(await source.routeFetches == [uuid(1)], "Route wird nicht erneut aus HealthKit gelesen")
        s = await store2.state(for: AdapterID.workout)
        #expect(s.confirmedAnchor == "1" && s.syncedCount == 1)
        #expect(await store2.state(for: AdapterID.route).syncedCount == 1)
        #expect(await store2.queueInfo().batchCount == 0)
    }

    @Test func routeFetchErrorKeepsWorkoutBatchPendingWithoutAnchor() async throws {
        let source = FakeSource()
        await source.appendWorkouts([.workout(makeWorkout(1))])
        let api = FakeAPI()
        let (engine, store, _, _, _) = try make(api: api, source: source, types: workoutOnly)
        await api.failRouteCall(1, with: .http(status: 500, detail: nil))
        await source.setRoute(uuid(1), makeRoute(points: 3))
        _ = await engine.run(trigger: .manual)
        #expect(await store.state(for: AdapterID.workout).confirmedAnchor == nil)
        #expect(await store.state(for: AdapterID.route).lastError == "upload: http 500")
        #expect(await engine.run(trigger: .manual) == .completed)
        #expect(await store.state(for: AdapterID.workout).confirmedAnchor == "1")
        #expect(await api.routeChunks.count == 1)
    }

    @Test func duplicateResponsesCountAsSuccessForWorkoutsAndRoutes() async throws {
        let source = FakeSource()
        await source.appendWorkouts([.workout(makeWorkout(1))])
        await source.setRoute(uuid(1), makeRoute(points: 5))
        let api = FakeAPI()
        await api.setAlwaysDuplicate(true)
        let (engine, store, _, _, _) = try make(api: api, source: source, types: workoutOnly)
        #expect(await engine.run(trigger: .manual) == .completed)
        #expect(await store.state(for: AdapterID.workout).confirmedAnchor == "1")
        #expect(await store.state(for: AdapterID.route).syncedCount == 1)
        #expect(await store.queueInfo().batchCount == 0)
    }

    @Test func routesAreSkippedWhenRouteTypeIsNotAvailable() async throws {
        let source = FakeSource()
        await source.appendWorkouts([.workout(makeWorkout(1))])
        await source.setRoute(uuid(1), makeRoute(points: 5))
        await source.setWithRoutes(false)
        let (engine, store, api, _, _) = try make(source: source, types: workoutOnly)
        #expect(await engine.run(trigger: .manual) == .completed)
        #expect(await api.routeChunks.isEmpty)
        #expect(await source.routeFetches.isEmpty)
        #expect(await store.state(for: AdapterID.workout).confirmedAnchor == "1")
    }

    @Test func offlineDuringWorkoutPostLeavesBatchForRetry() async throws {
        let source = FakeSource()
        await source.appendWorkouts([.workout(makeWorkout(1))])
        let api = FakeAPI()
        await api.queueFailures([.offline("x")])
        let (engine, store, _, _, _) = try make(api: api, source: source, types: workoutOnly)
        #expect(await engine.run(trigger: .manual) == .offline)
        #expect(await store.state(for: AdapterID.workout).confirmedAnchor == nil)
        #expect(await store.queueInfo().batchesByType[AdapterID.workout] == 1)
        #expect(await engine.run(trigger: .manual) == .completed)
        #expect(await api.workoutBatches.count == 1)
    }

    // EKG

    @Test func ecgIsSentTenPerBatchWithRawVoltages() async throws {
        let source = FakeSource()
        await source.appendEcg((1...12).map { .ecg(makeEcg($0)) })
        let (engine, store, api, _, _) = try make(source: source, types: [ecgType])
        #expect(await engine.run(trigger: .manual) == .completed)
        let batches = await api.ecgBatches
        #expect(batches.map(\.records.count) == [10, 2])
        #expect(batches.first?.records.first?.voltagesUV == [0, 1, 2])
        let s = await store.state(for: AdapterID.ecg)
        #expect(s.confirmedAnchor == "12" && s.syncedCount == 12 && s.historyComplete)
    }

    @Test func ecgDeletionsAreSplitAt500() {
        let page = SourcePage(ecgRecords: [makeEcg(1)], deletedUUIDs: (0..<501).map { _ in UUID() }, newAnchor: "z")
        let batches = SyncEngine.batches(for: AdapterID.ecg, kind: .ecg, page: page, completesHistory: true)
        #expect(batches.count == 2)
        #expect(batches[0].deletedUUIDs.count == 500 && batches[0].anchor == nil && batches[0].ecgRecords.count == 1)
        #expect(batches[1].deletedUUIDs.count == 1 && batches[1].anchor == "z" && batches[1].historyComplete)
    }

    @Test func ecgAnchorWaitsForServerConfirmation() async throws {
        let source = FakeSource()
        await source.appendEcg([.ecg(makeEcg(1))])
        let api = FakeAPI()
        await api.queueFailures([.offline("x")])
        let (engine, store, _, _, _) = try make(api: api, source: source, types: [ecgType])
        _ = await engine.run(trigger: .manual)
        let s = await store.state(for: AdapterID.ecg)
        #expect(s.confirmedAnchor == nil && s.enqueuedAnchor == "1")
        _ = await engine.run(trigger: .manual)
        #expect(await store.state(for: AdapterID.ecg).confirmedAnchor == "1")
        #expect(await api.ecgBatches.count == 1)
    }

    // Aktivität

    @Test func activityFirstRunWalksBlocksAndConfirmsLastCompleteDay() async throws {
        let source = FakeSource()
        await source.setSummaries([makeSummary("2014-02-10"), makeSummary("2020-06-01"), makeSummary("2026-10-01"),
                                   makeSummary("2026-10-03")]) // "heute" der Attrappe ist 2026-10-03
        let (engine, store, api, _, _) = try make(source: source, types: [activityType])
        #expect(await engine.run(trigger: .manual) == .completed)
        let batches = await api.activityBatches
        #expect(batches.first?.summaries.map(\.day) == ["2014-02-10"])
        #expect(batches.allSatisfy { !$0.summaries.isEmpty })
        let anchors = batches.compactMap(\.anchor)
        #expect(anchors == anchors.sorted() && Set(anchors).count == anchors.count)
        #expect(batches.map(\.historyComplete).filter { $0 }.count == 1 && batches.last?.historyComplete == true)
        let s = await store.state(for: AdapterID.activitySummary)
        #expect(s.confirmedAnchor == "2026-10-02" && s.historyComplete)
        // heute ist unvollständig und zählt nicht
        #expect(s.syncedCount == 3)
    }

    @Test func activitySecondRunResendsLastSevenDaysIdempotently() async throws {
        let source = FakeSource()
        await source.setSummaries([makeSummary("2026-09-20"), makeSummary("2026-09-30")])
        let (engine, store, api, _, _) = try make(source: source, types: [activityType])
        _ = await engine.run(trigger: .manual)
        let firstCount = await api.activityBatches.count
        #expect(await store.state(for: AdapterID.activitySummary).confirmedAnchor == "2026-10-02")

        await source.setToday(Date(timeIntervalSince1970: 1_791_000_000 + 86_400 * 2)) // 2026-10-05
        await source.setSummaries([makeSummary("2026-09-20"), makeSummary("2026-09-30"), makeSummary("2026-10-03")])
        _ = await engine.run(trigger: .manual)
        let batches = await api.activityBatches
        #expect(batches.count == firstCount + 1)
        // ab Anker minus 7 Tage = 2026-09-25: 09-20 fehlt, 09-30 und 10-03 sind dabei
        #expect(batches.last?.summaries.map(\.day) == ["2026-09-30", "2026-10-03"])
        let s = await store.state(for: AdapterID.activitySummary)
        #expect(s.confirmedAnchor == "2026-10-04")
        #expect(s.syncedCount == 3) // 09-20, 09-30, 10-03; Wiederholungen zählen nicht doppelt
    }

    @Test func activityWithoutDataStillCompletesHistoryOnce() async throws {
        let (engine, store, api, source, _) = try make(types: [activityType])
        _ = await engine.run(trigger: .manual)
        let batches = await api.activityBatches
        #expect(batches.count == 1 && batches[0].summaries.isEmpty && batches[0].historyComplete)
        #expect(await store.state(for: AdapterID.activitySummary).confirmedAnchor == "2026-10-02")
        _ = await engine.run(trigger: .manual)
        #expect(await api.activityBatches.count == 1)
        _ = source
    }

    @Test func activityOfflineKeepsAnchorUnconfirmed() async throws {
        let source = FakeSource()
        await source.setSummaries([makeSummary("2026-09-30")])
        let api = FakeAPI()
        await api.queueFailures([.offline("x")])
        let (engine, store, _, _, _) = try make(api: api, source: source, types: [activityType])
        #expect(await engine.run(trigger: .manual) == .offline)
        #expect(await store.state(for: AdapterID.activitySummary).confirmedAnchor == nil)
        #expect(await engine.run(trigger: .manual) == .completed)
        #expect(await store.state(for: AdapterID.activitySummary).confirmedAnchor == "2026-10-02")
    }

    // Allgemein

    @Test func eachAdapterIsSyncedUnderItsCatalogIdentifier() async throws {
        let source = FakeSource()
        await source.appendWorkouts([.workout(makeWorkout(1))])
        await source.appendEcg([.ecg(makeEcg(1))])
        let (engine, store, _, _, _) = try make(source: source)
        _ = await engine.run(trigger: .manual)
        let ids = Set(await store.allStates().keys)
        #expect(ids == [AdapterID.workout, AdapterID.route, AdapterID.ecg, AdapterID.activitySummary])
        #expect(Set(await source.fetchedTypes) == [AdapterID.workout, AdapterID.ecg, AdapterID.activitySummary],
                "Routen haben keinen eigenen Abruf")
    }

    @Test func clearQueueRemovesRouteChunksAndRollsBackAnchors() async throws {
        let source = FakeSource()
        await source.appendWorkouts([.workout(makeWorkout(1))])
        await source.setRoute(uuid(1), makeRoute(points: 10))
        let api = FakeAPI()
        await api.failRouteCall(1)
        let (engine, store, _, _, _) = try make(api: api, source: source, types: workoutOnly)
        _ = await engine.run(trigger: .manual)
        #expect(await store.queueInfo().batchCount == 2)
        try await store.clearQueue()
        #expect(await store.queueInfo().batchCount == 0)
        #expect(await store.state(for: AdapterID.workout).enqueuedAnchor == nil)
    }

    @Test func snapshotCountsPerAdapterType() async throws {
        let source = FakeSource()
        await source.appendWorkouts([.workout(makeWorkout(1))])
        await source.setRoute(uuid(1), makeRoute(points: 3))
        let (engine, _, _, _, _) = try make(source: source, types: workoutOnly)
        _ = await engine.run(trigger: .manual)
        let snap = await engine.snapshot()
        #expect(snap.states[AdapterID.workout]?.syncedCount == 1)
        #expect(snap.states[AdapterID.route]?.syncedCount == 1)
        #expect(snap.totalSynced == 2)
    }
}
