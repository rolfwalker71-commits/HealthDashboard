import Foundation
import Testing
@testable import HealthSyncKit

@Suite("SyncStore")
struct SyncStoreTests {
    @Test func persistenceRoundtripIncludingQueueFiles() async throws {
        let dir = tempDirectory()
        let store = try SyncStore(directory: dir)
        let batch = try await store.enqueue(PendingBatch(
            dataType: "T", samples: [makeSample(1)], deletedUUIDs: [UUID()], anchor: "7", historyComplete: true))
        try await store.updateState("T") { $0.syncedCount = 42; $0.lastError = "x" }

        let again = try SyncStore(directory: dir)
        let s = await again.state(for: "T")
        #expect(s.syncedCount == 42 && s.enqueuedAnchor == "7" && s.confirmedAnchor == nil)
        let pending = await again.pendingBatches(for: "T")
        #expect(pending.map(\.batchID) == [batch.batchID])
        #expect(pending[0].samples == batch.samples && pending[0].anchor == "7" && pending[0].historyComplete)
        #expect(await again.queueInfo().batchCount == 1)
        #expect(await again.queueInfo().bytes > 0)
    }

    @Test func confirmMovesAnchorAndDeletesFile() async throws {
        let store = try SyncStore(directory: tempDirectory())
        let b = try await store.enqueue(PendingBatch(dataType: "T", samples: [makeSample(1), makeSample(2)],
                                                     deletedUUIDs: [], anchor: "2", historyComplete: true))
        try await store.confirm(b)
        let s = await store.state(for: "T")
        #expect(s.confirmedAnchor == "2" && s.syncedCount == 2 && s.historyComplete && s.lastSuccess != nil)
        #expect(await store.pendingBatches(for: "T").isEmpty)
    }

    @Test func batchesKeepOrder() async throws {
        let store = try SyncStore(directory: tempDirectory())
        var ids: [UUID] = []
        for i in 0..<12 {
            let b = try await store.enqueue(PendingBatch(dataType: "T", samples: [], deletedUUIDs: [], anchor: "\(i)", historyComplete: false))
            ids.append(b.batchID)
        }
        #expect(await store.pendingBatches(for: "T").map(\.batchID) == ids)
    }

    @Test func clearQueueRollsBackEnqueuedAnchor() async throws {
        let store = try SyncStore(directory: tempDirectory())
        let b = try await store.enqueue(PendingBatch(dataType: "T", samples: [makeSample(1)], deletedUUIDs: [], anchor: "1", historyComplete: false))
        try await store.confirm(b)
        _ = try await store.enqueue(PendingBatch(dataType: "T", samples: [makeSample(2)], deletedUUIDs: [], anchor: "2", historyComplete: false))
        try await store.clearQueue()
        let s = await store.state(for: "T")
        #expect(s.enqueuedAnchor == "1" && s.confirmedAnchor == "1")
        #expect(await store.queueInfo().batchCount == 0)
    }

    @Test func resetAllForgetsEverything() async throws {
        let store = try SyncStore(directory: tempDirectory())
        _ = try await store.enqueue(PendingBatch(dataType: "T", samples: [], deletedUUIDs: [], anchor: "1", historyComplete: true))
        try await store.resetAll()
        #expect(await store.allStates().isEmpty)
        #expect(await store.queueInfo().batchCount == 0)
    }

    @Test func corruptStateFileDoesNotCrash() async throws {
        let dir = tempDirectory()
        try FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
        try Data("kein json".utf8).write(to: dir.appendingPathComponent("state.json"))
        let store = try SyncStore(directory: dir)
        #expect(await store.allStates().isEmpty)
        #expect(FileManager.default.fileExists(atPath: dir.appendingPathComponent("state.corrupt.json").path))
    }
}

@Suite("Katalog")
struct CatalogTests {
    @Test func bundledCatalogLoadsWithUniqueIDs() throws {
        let catalog = try Catalog.bundled()
        #expect(catalog.version == 1)
        #expect(Set(catalog.types.map(\.id)).count == catalog.types.count)
        #expect(catalog.syncTypes.count == 174)
        #expect(catalog.adapterTypes.count == 4)
        #expect(catalog.unsupportedTypes.count == 8)
        #expect(catalog.localOnlyTypes.count == 7)
    }

    @Test func adapterUnsupportedAndLocalOnlyAreNeverPlainSynced() throws {
        let catalog = try Catalog.bundled()
        let synced = Set(catalog.syncTypes.map(\.id))
        for t in catalog.adapterTypes + catalog.unsupportedTypes + catalog.localOnlyTypes { #expect(!synced.contains(t.id)) }
        #expect(catalog.localOnlyTypes.allSatisfy { $0.kind == "clinical" })
        #expect(catalog.syncTypes.allSatisfy { $0.kind == "quantity" || $0.kind == "category" })
        #expect(Set(catalog.adapterTypes.map(\.id)) == [
            AdapterID.workout, AdapterID.route, AdapterID.ecg, AdapterID.activitySummary])
        let all = catalog.syncTypes.count + catalog.adapterTypes.count + catalog.unsupportedTypes.count + catalog.localOnlyTypes.count
        #expect(all == catalog.types.count - 1)  // ohne HRV (RMSSD), die nur Android liefert
    }

    @Test func importTypesAreSyncPlusAdapterOnly() throws {
        let catalog = try Catalog.bundled()
        let ids = Set(catalog.importTypes.map(\.id))
        #expect(ids.count == catalog.syncTypes.count + catalog.adapterTypes.count)
        for t in catalog.unsupportedTypes + catalog.localOnlyTypes { #expect(!ids.contains(t.id)) }
        #expect(catalog.unsupportedTypes.map(\.id).contains("HKDataTypeIdentifierHeartbeatSeries"))
        #expect(catalog.unsupportedTypes.map(\.id).contains("HKAudiogramSampleType"))
        #expect(catalog.unsupportedTypes.map(\.id).contains("HKStateOfMindType"))
        #expect(catalog.unsupportedTypes.filter { $0.kind == "characteristic" }.count == 5)
    }

    @Test func syncModeDecodesUnsupported() throws {
        #expect(try JSONDecoder().decode(SyncMode.self, from: Data(#""unsupported""#.utf8)) == .unsupported)
    }

    @Test func quantityTypesHaveUnitsAndNamesInBothLanguages() throws {
        let catalog = try Catalog.bundled()
        for t in catalog.syncTypes {
            #expect(!t.name.de.isEmpty && !t.name.en.isEmpty)
            #expect(!t.name.de.contains("ß") && !t.name.en.contains("ß"))
            if t.kind == "quantity" { #expect(t.unit != nil && catalog.units.contains(t.unit!)) }
        }
    }
}

@Suite("Format und DTO")
struct FormatTests {
    @Test func dateTimeUses24HourSwissPattern() {
        var cal = Calendar(identifier: .gregorian)
        cal.timeZone = TimeZone(identifier: "Europe/Zurich")!
        let date = cal.date(from: DateComponents(year: 2026, month: 10, day: 9, hour: 18, minute: 30))!
        #expect(Formatting.dateTime(date, timeZone: cal.timeZone) == "09.10.2026 18:30")
        #expect(Formatting.day(date, timeZone: cal.timeZone) == "09.10.2026")
        let morning = cal.date(from: DateComponents(year: 2026, month: 1, day: 2, hour: 7, minute: 5))!
        #expect(Formatting.dateTime(morning, timeZone: cal.timeZone) == "02.01.2026 07:05")
    }

    @Test func numbersFollowSwissConvention() {
        // Je nach OS-Version ist das Tausendertrennzeichen ' oder ’
        #expect(Formatting.number(1234567).replacingOccurrences(of: "’", with: "'") == "1'234'567")
        #expect(Formatting.number(12) == "12")
        #expect(Formatting.bytes(1_500_000) == "1.5 MB")
        #expect(Formatting.bytes(512) == "512 B")
    }

    @Test func batchJSONUsesSnakeCaseAndUTCISODates() throws {
        let sample = SampleDTO(
            hkUUID: UUID(uuidString: "00000000-0000-0000-0000-000000000001")!,
            start: Date(timeIntervalSince1970: 1_791_570_600), end: Date(timeIntervalSince1970: 1_791_570_660),
            value: 61.5, unit: "count/min", sourceName: "Watch", sourceBundle: "com.apple.health",
            sourceDevice: "Apple Watch",
            metadata: ["HKWasUserEntered": .bool(false), "n": .int(3), "d": .double(1.5), "s": .string("x")]
        )
        let batch = BatchRequest(
            batchID: UUID(), deviceID: UUID(), dataType: "HKQuantityTypeIdentifierHeartRate",
            samples: [sample], deletedUUIDs: [UUID()], anchor: "YWJj", historyComplete: false)
        let data = try JSONCoding.encoder().encode(batch)
        let json = try JSONSerialization.jsonObject(with: data) as! [String: Any]
        #expect(Set(json.keys) == ["batch_id", "device_id", "data_type", "samples", "deleted_uuids", "anchor", "history_complete"])
        let s = (json["samples"] as! [[String: Any]])[0]
        #expect(s["start"] as? String == "2026-10-09T18:30:00.000Z")
        #expect(s["hk_uuid"] != nil && s["source_bundle"] != nil && s["source_device"] != nil)
        #expect(s["category_value"] == nil)
        let meta = s["metadata"] as! [String: Any]
        #expect(meta["HKWasUserEntered"] as? Bool == false && meta["n"] as? Int == 3 && meta["d"] as? Double == 1.5)
        // Roundtrip
        let back = try JSONCoding.decoder().decode(BatchRequest.self, from: data)
        #expect(back == batch)
    }

    @Test func decoderAcceptsServerDateVariants() {
        let expected = Date(timeIntervalSince1970: 1_791_570_600)
        for text in ["2026-10-09T18:30:00Z", "2026-10-09T18:30:00.000Z", "2026-10-09T18:30:00+00:00",
                     "2026-10-09T20:30:00+02:00", "2026-10-09T18:30:00", "2026-10-09T18:30:00.123456"] {
            let d = JSONCoding.date(from: text)
            #expect(d != nil && abs(d!.timeIntervalSince(expected)) < 1, "\(text)")
        }
    }

    @Test func deviceDTODecodesServerPayload() throws {
        let json = #"{"id":"00000000-0000-0000-0000-000000000001","name":"iPhone","platform":"ios","model":null,"app_version":"1.0","created_at":"2026-10-09T16:30:00.123456Z","last_seen_at":null,"revoked_at":null}"#
        let d = try JSONCoding.decoder().decode(DeviceDTO.self, from: Data(json.utf8))
        #expect(d.name == "iPhone" && d.lastSeenAt == nil && d.appVersion == "1.0")
    }
}
