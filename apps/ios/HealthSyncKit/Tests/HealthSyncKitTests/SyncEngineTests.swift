import Foundation
import Testing
@testable import HealthSyncKit

@Suite("SyncEngine")
struct SyncEngineTests {
    let device = UUID()

    func make(
        samples: Int, pageSize: Int = 2, dir: URL = tempDirectory(), api: FakeAPI = FakeAPI(),
        source: FakeSource? = nil
    ) throws -> (SyncEngine, SyncStore, FakeAPI, FakeSource, URL) {
        let store = try SyncStore(directory: dir)
        let src = source ?? FakeSource(samples: samples)
        let device = self.device
        let engine = SyncEngine(
            api: api, store: store, source: src, catalog: testCatalog(),
            deviceID: { device }, pageSize: pageSize
        )
        return (engine, store, api, src, dir)
    }

    @Test func pagesAreSentAsSeparateBatchesAndAnchorAdvances() async throws {
        let (engine, store, api, _, _) = try make(samples: 5)
        let outcome = await engine.run(trigger: .manual)
        #expect(outcome == .completed)
        let batches = await api.received
        #expect(batches.map(\.anchor) == ["2", "4", "5"])
        #expect(batches.map(\.historyComplete) == [false, false, true])
        #expect(Set(batches.map(\.batchID)).count == 3)
        let s = await store.state(for: heartRate.id)
        #expect(s.confirmedAnchor == "5")
        #expect(s.enqueuedAnchor == "5")
        #expect(s.syncedCount == 5)
        #expect(s.historyComplete)
        #expect(await store.queueInfo().batchCount == 0)
    }

    @Test func anchorIsNotConfirmedWhileOfflineAndBatchSurvives() async throws {
        let (engine, store, api, _, _) = try make(samples: 5)
        await api.queueFailures([.offline("x")])
        let first = await engine.run(trigger: .manual)
        #expect(first == .offline)
        var s = await store.state(for: heartRate.id)
        #expect(s.confirmedAnchor == nil)
        #expect(s.enqueuedAnchor == "2")
        #expect(await store.queueInfo().batchCount == 1)
        #expect(await api.received.isEmpty)

        let second = await engine.run(trigger: .manual)
        #expect(second == .completed)
        s = await store.state(for: heartRate.id)
        #expect(s.confirmedAnchor == "5")
        // jedes Sample genau einmal angekommen
        let ids = await api.allSampleIDs
        #expect(ids.count == 5 && Set(ids).count == 5)
        #expect(await store.queueInfo().batchCount == 0)
    }

    @Test func resumeAfterAbortInTheMiddleWithNewEngineInstance() async throws {
        let dir = tempDirectory()
        let (_, store, api, source, _) = try make(samples: 5, dir: dir)
        // erster Batch geht durch, der zweite scheitert
        let flaky = FlakyAPI(base: api, failOnCall: 2)
        let device = self.device
        let flakyEngine = SyncEngine(api: flaky, store: store, source: source, catalog: testCatalog(),
                                     deviceID: { device }, pageSize: 2)
        let r = await flakyEngine.run(trigger: .manual)
        #expect(r == .completedWithErrors(1))
        var s = await store.state(for: heartRate.id)
        #expect(s.confirmedAnchor == "2")
        #expect(s.enqueuedAnchor == "4")
        #expect(await store.queueInfo().batchCount == 1)

        // "Neustart": neuer Store auf demselben Ordner, neue Engine
        let store2 = try SyncStore(directory: dir)
        let engine2 = SyncEngine(api: api, store: store2, source: source, catalog: testCatalog(),
                                 deviceID: { device }, pageSize: 2)
        #expect(await engine2.run(trigger: .manual) == .completed)
        s = await store2.state(for: heartRate.id)
        #expect(s.confirmedAnchor == "5")
        let ids = await api.allSampleIDs
        #expect(ids.count == 5 && Set(ids).count == 5)
    }

    @Test func duplicateResponseCountsAsSuccess() async throws {
        let (engine, store, api, _, _) = try make(samples: 3)
        await api.setAlwaysDuplicate(true)
        #expect(await engine.run(trigger: .manual) == .completed)
        let s = await store.state(for: heartRate.id)
        #expect(s.confirmedAnchor == "3")
        #expect(await store.queueInfo().batchCount == 0)
    }

    @Test func deletionsAreSentAsDeletedUUIDs() async throws {
        let source = FakeSource(samples: 0)
        let gone = UUID()
        await source.append([.sample(makeSample(1)), .deleted(gone)])
        let (engine, _, api, _, _) = try make(samples: 0, pageSize: 10, source: source)
        _ = await engine.run(trigger: .manual)
        let batches = await api.received
        #expect(batches.count == 1)
        #expect(batches[0].deletedUUIDs == [gone])
        #expect(batches[0].samples.count == 1)
    }

    @Test func historyCompleteOnlyWhenPageIsNotFull() async throws {
        // genau eine volle Seite: nicht vollständig, dann leere Seite -> vollständig
        let (engine, _, api, _, _) = try make(samples: 2, pageSize: 2)
        _ = await engine.run(trigger: .manual)
        let batches = await api.received
        #expect(batches.map(\.historyComplete) == [false, true])
        #expect(batches.last?.samples.isEmpty == true)
    }

    @Test func emptySourceMarksHistoryCompleteOnceAndThenSendsNothing() async throws {
        let (engine, store, api, _, _) = try make(samples: 0)
        _ = await engine.run(trigger: .manual)
        #expect(await api.received.count == 1)
        #expect(await api.received[0].historyComplete)
        #expect(await store.state(for: heartRate.id).historyComplete)
        _ = await engine.run(trigger: .manual)
        #expect(await api.received.count == 1)
    }

    @Test func newDataAfterCompletionIsNotMarkedHistoryComplete() async throws {
        let (engine, _, api, source, _) = try make(samples: 1, pageSize: 5)
        _ = await engine.run(trigger: .manual)
        await source.append([.sample(makeSample(2))])
        _ = await engine.run(trigger: .manual)
        let batches = await api.received
        #expect(batches.count == 2)
        #expect(batches[0].historyComplete)
        #expect(!batches[1].historyComplete)
    }

    @Test func automaticTriggersRespectBackoffManualDoesNot() async throws {
        let (engine, _, api, _, _) = try make(samples: 1, pageSize: 5)
        await api.queueFailures([.offline("x")])
        #expect(await engine.run(trigger: .launch) == .offline)
        #expect(await engine.run(trigger: .foreground) == .skippedBackoff)
        #expect(await engine.run(trigger: .observer) == .skippedBackoff)
        #expect(await engine.run(trigger: .manual) == .completed)
    }

    @Test func lockedHealthDatabaseDefersWithoutErrorOrBackoff() async throws {
        let (engine, store, _, source, _) = try make(samples: 1, pageSize: 5)
        await source.setFailNext(NSError(domain: "com.apple.healthkit", code: 6))
        #expect(await engine.run(trigger: .launch) == .deferred)
        let meta = await store.meta()
        #expect(meta.backoffUntil == nil)
        #expect(meta.consecutiveFailures == 0)
        #expect(meta.lastError == nil)
        #expect(await engine.run(trigger: .foreground) == .completed)
    }

    @Test func unauthorizedStopsRun() async throws {
        let (engine, _, api, _, _) = try make(samples: 1, pageSize: 5)
        await api.queueFailures([.unauthorized])
        #expect(await engine.run(trigger: .manual) == .notAuthenticated)
    }

    @Test func serverErrorIsRecordedPerTypeAndReported() async throws {
        let (engine, store, api, _, _) = try make(samples: 1, pageSize: 5)
        await api.queueFailures([.http(status: 500, detail: nil)])
        #expect(await engine.run(trigger: .manual) == .completedWithErrors(1))
        let s = await store.state(for: heartRate.id)
        #expect(s.lastError == "upload: http 500")
        #expect(await api.errorReports == ["upload: http 500"])
        #expect(await store.queueInfo().batchCount == 1)
    }

    @Test func sourceErrorKeepsAnchorAndIsRetriedLater() async throws {
        let (engine, store, _, source, _) = try make(samples: 3, pageSize: 5)
        await source.setFailNext(NSError(domain: "HK", code: 5))
        #expect(await engine.run(trigger: .manual) == .completedWithErrors(1))
        #expect(await store.state(for: heartRate.id).confirmedAnchor == nil)
        #expect(await engine.run(trigger: .manual) == .completed)
        #expect(await store.state(for: heartRate.id).confirmedAnchor == "3")
    }

    @Test func parallelRunsNeverDuplicateWork() async throws {
        let (engine, _, api, _, _) = try make(samples: 6, pageSize: 2)
        async let a = engine.run(trigger: .manual)
        async let b = engine.run(trigger: .observer)
        async let c = engine.run(trigger: .foreground)
        _ = await (a, b, c)
        let ids = await api.allSampleIDs
        #expect(ids.count == 6 && Set(ids).count == 6)
    }

    @Test func serverAnchorIsAdoptedWhenLocalStateIsEmpty() async throws {
        let (engine, store, api, source, _) = try make(samples: 5, pageSize: 10)
        await api.setRemoteState([ServerSyncState(dataType: heartRate.id, anchor: "3", historyComplete: true,
                                                  sampleCount: 3, lastSyncedAt: nil)])
        _ = await engine.run(trigger: .manual)
        #expect(await source.fetchAnchors.first == "3")
        let ids = await api.allSampleIDs
        #expect(ids.count == 2)
        #expect(await store.state(for: heartRate.id).syncedCount == 5)
        _ = await engine.run(trigger: .manual)
        #expect(await api.stateCalls == 1)
    }

    @Test func deletionsAreSplitIntoBatchesOf5000WithAnchorOnLast() {
        let page = SourcePage(samples: [makeSample(1)], deletedUUIDs: (0..<5001).map { _ in UUID() }, newAnchor: "9")
        let batches = SyncEngine.batches(for: "t", page: page, completesHistory: true)
        #expect(batches.count == 2)
        #expect(batches[0].anchor == nil && batches[0].samples.count == 1 && !batches[0].historyComplete)
        #expect(batches[1].anchor == "9" && batches[1].samples.isEmpty && batches[1].historyComplete)
        #expect(batches[0].deletedUUIDs.count == 5000 && batches[1].deletedUUIDs.count == 1)
    }

    @Test func snapshotReportsRealCounters() async throws {
        let (engine, _, _, _, _) = try make(samples: 3, pageSize: 5)
        _ = await engine.run(trigger: .manual)
        let snap = await engine.snapshot()
        #expect(snap.totalSynced == 3)
        #expect(!snap.isRunning)
        #expect(snap.meta.lastSuccessAt != nil)
        #expect(snap.lastOutcome == .completed)
    }
}

/// Reicht an die Attrappe weiter, lässt aber den n-ten Aufruf mit 500 scheitern.
actor FlakyAPI: SyncAPI {
    let base: FakeAPI
    let failOnCall: Int
    var calls = 0
    init(base: FakeAPI, failOnCall: Int) { self.base = base; self.failOnCall = failOnCall }

    func postBatch(_ batch: BatchRequest) async throws -> BatchResponse {
        calls += 1
        if calls == failOnCall { throw APIError.http(status: 500, detail: nil) }
        return try await base.postBatch(batch)
    }
    func postWorkouts(_ batch: WorkoutBatchRequest) async throws -> BatchResponse { try await base.postWorkouts(batch) }
    func postRouteChunk(workoutUUID: UUID, _ chunk: RouteChunkRequest) async throws -> RouteChunkResponse {
        try await base.postRouteChunk(workoutUUID: workoutUUID, chunk)
    }
    func postActivitySummaries(_ batch: ActivityBatchRequest) async throws -> BatchResponse {
        try await base.postActivitySummaries(batch)
    }
    func postEcg(_ batch: EcgBatchRequest) async throws -> BatchResponse { try await base.postEcg(batch) }
    func syncState(deviceID: UUID) async throws -> [ServerSyncState] { try await base.syncState(deviceID: deviceID) }
    func reportError(deviceID: UUID?, dataType: String?, message: String) async {
        await base.reportError(deviceID: deviceID, dataType: dataType, message: message)
    }
}
