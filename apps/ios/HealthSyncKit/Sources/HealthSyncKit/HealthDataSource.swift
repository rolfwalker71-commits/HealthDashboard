import Foundation

/// Eine Seite neuer Daten aus HealthKit (oder einer Test-Quelle).
public struct SourcePage: Sendable, Equatable {
    public var samples: [SampleDTO]
    public var deletedUUIDs: [UUID]
    /// Anker (base64) nach dieser Seite.
    public var newAnchor: String?

    public init(samples: [SampleDTO] = [], deletedUUIDs: [UUID] = [], newAnchor: String? = nil) {
        self.samples = samples
        self.deletedUUIDs = deletedUUIDs
        self.newAnchor = newAnchor
    }

    public var itemCount: Int { samples.count + deletedUUIDs.count }
}

/// Abstraktion über HealthKit, damit die Pipeline ohne Gerät testbar ist.
public protocol HealthDataSource: Sendable {
    /// Katalogtypen (sync), die auf diesem Gerät abfragbar sind.
    func supportedTypes(in catalog: Catalog) async -> [CatalogType]
    func fetchPage(type: CatalogType, anchor: String?, limit: Int) async throws -> SourcePage
}
