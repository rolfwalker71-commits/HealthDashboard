import Foundation
import Testing
@testable import HealthSyncKit

@Suite struct WidgetStatusTests {
    @Test func roundTrip() throws {
        let date = Date(timeIntervalSince1970: 1_800_000_000)
        let status = WidgetStatus(lastSuccessAt: date, syncedCount: 1_234_567, state: .error, historyPercent: 42, updatedAt: date)
        let decoded = try WidgetStatus.decode(status.encoded())
        #expect(decoded == status)
    }

    @Test func jsonContainsOnlyStatusFields() throws {
        let json = try JSONSerialization.jsonObject(with: WidgetStatus().encoded()) as? [String: Any]
        #expect(Set(json?.keys.map { $0 } ?? []) == ["syncedCount", "state", "historyPercent", "updatedAt"])
    }

    @Test func staleAfter48Hours() {
        let now = Date(timeIntervalSince1970: 1_800_000_000)
        let fresh = WidgetStatus(lastSuccessAt: now.addingTimeInterval(-47 * 3600))
        let old = WidgetStatus(lastSuccessAt: now.addingTimeInterval(-48 * 3600 - 1))
        #expect(!fresh.isStale(now: now))
        #expect(old.isStale(now: now))
        #expect(WidgetStatus().isStale(now: now))
        #expect(WidgetStatus(lastSuccessAt: now.addingTimeInterval(60)).age(now: now) == 0)
    }

    @Test func percent() {
        #expect(WidgetStatus.percent(done: 0, total: 0) == 0)
        #expect(WidgetStatus.percent(done: 1, total: 3) == 33)
        #expect(WidgetStatus.percent(done: 2, total: 3) == 67)
        #expect(WidgetStatus.percent(done: 5, total: 5) == 100)
        #expect(WidgetStatus.percent(done: 9, total: 5) == 100)
        #expect(WidgetStatus(historyPercent: 250).historyPercent == 100)
        #expect(WidgetStatus(syncedCount: -3).syncedCount == 0)
    }

    @Test func saveAndLoadViaDefaults() throws {
        let suite = "widget-status-test-\(UUID().uuidString)"
        let defaults = try #require(UserDefaults(suiteName: suite))
        defer { defaults.removePersistentDomain(forName: suite) }
        #expect(WidgetStatus.load(from: defaults) == nil)
        let status = WidgetStatus(lastSuccessAt: Date(timeIntervalSince1970: 1_800_000_000), syncedCount: 7, state: .ok, historyPercent: 100, updatedAt: Date(timeIntervalSince1970: 1_800_000_100))
        status.save(to: defaults)
        #expect(WidgetStatus.load(from: defaults) == status)
        WidgetStatus.clear(in: defaults)
        #expect(WidgetStatus.load(from: defaults) == nil)
    }
}
