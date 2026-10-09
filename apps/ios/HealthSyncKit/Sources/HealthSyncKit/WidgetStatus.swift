import Foundation

/// Zustand der Synchronisation, wie ihn das Widget anzeigt.
public enum WidgetSyncState: String, Codable, Sendable, Equatable {
    case ok, error, pending
}

/// Kleiner Status für das Home-Bildschirm-Widget. Enthält bewusst nur Zeitpunkt, Zähler, Zustand
/// und Fortschritt – keine Gesundheitswerte, keine Tokens, keine Adressen.
public struct WidgetStatus: Codable, Sendable, Equatable {
    /// App Group, über die App und Widget den Status teilen.
    public static let appGroup = "group.ch.rolfwalker.healthsync"
    public static let defaultsKey = "widgetStatus"
    /// Nach so vielen Stunden ohne erfolgreiche Synchronisation gilt der Stand als veraltet.
    public static let staleAfterHours = 48

    public var lastSuccessAt: Date?
    public var syncedCount: Int
    public var state: WidgetSyncState
    /// Fortschritt des Verlaufsimports, 0 bis 100.
    public var historyPercent: Int
    /// Zeitpunkt, zu dem die App diesen Status geschrieben hat.
    public var updatedAt: Date

    public init(
        lastSuccessAt: Date? = nil, syncedCount: Int = 0, state: WidgetSyncState = .pending,
        historyPercent: Int = 0, updatedAt: Date = Date()
    ) {
        self.lastSuccessAt = lastSuccessAt
        self.syncedCount = max(0, syncedCount)
        self.state = state
        self.historyPercent = min(100, max(0, historyPercent))
        self.updatedAt = updatedAt
    }

    /// Prozent (gerundet, 0 bis 100) aus abgeschlossenen und gesamten Typen; ohne Typen 0.
    public static func percent(done: Int, total: Int) -> Int {
        guard total > 0 else { return 0 }
        return min(100, max(0, Int((Double(done) / Double(total) * 100).rounded())))
    }

    /// Alter der letzten erfolgreichen Synchronisation in Sekunden (nil, wenn es noch keine gab).
    public func age(now: Date = Date()) -> TimeInterval? {
        lastSuccessAt.map { max(0, now.timeIntervalSince($0)) }
    }

    /// Veraltet: mehr als 48 h seit der letzten erfolgreichen Synchronisation (oder noch nie).
    public func isStale(now: Date = Date()) -> Bool {
        guard let age = age(now: now) else { return true }
        return age > Double(Self.staleAfterHours) * 3600
    }

    // MARK: Ablage

    public func encoded() throws -> Data {
        let encoder = JSONEncoder()
        encoder.dateEncodingStrategy = .iso8601
        return try encoder.encode(self)
    }

    public static func decode(_ data: Data) throws -> WidgetStatus {
        let decoder = JSONDecoder()
        decoder.dateDecodingStrategy = .iso8601
        return try decoder.decode(WidgetStatus.self, from: data)
    }

    /// Schreibt den Status in die App-Group-Defaults (`nil`: Standard-Defaults, nur für Tests).
    public func save(to defaults: UserDefaults? = UserDefaults(suiteName: WidgetStatus.appGroup)) {
        guard let defaults, let data = try? encoded() else { return }
        defaults.set(data, forKey: Self.defaultsKey)
    }

    public static func load(from defaults: UserDefaults? = UserDefaults(suiteName: WidgetStatus.appGroup)) -> WidgetStatus? {
        guard let data = defaults?.data(forKey: defaultsKey) else { return nil }
        return try? decode(data)
    }

    public static func clear(in defaults: UserDefaults? = UserDefaults(suiteName: WidgetStatus.appGroup)) {
        defaults?.removeObject(forKey: defaultsKey)
    }
}
