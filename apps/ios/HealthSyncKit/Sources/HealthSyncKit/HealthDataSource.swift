import Foundation

/// Eine Seite neuer Daten aus HealthKit (oder einer Test-Quelle).
/// Je Katalogtyp ist genau eine der Listen belegt (Samples, Workouts, Aktivitätstage oder EKGs).
public struct SourcePage: Sendable, Equatable {
    public var samples: [SampleDTO]
    public var workouts: [WorkoutDTO]
    public var summaries: [ActivitySummaryDTO]
    public var ecgRecords: [EcgRecordDTO]
    public var deletedUUIDs: [UUID]
    /// Anker nach dieser Seite (Samples/Workouts/EKG: base64; Aktivität: letzter vollständiger Tag).
    public var newAnchor: String?
    /// Nur wenn die Quelle selbst entscheidet (Aktivität), ob weitere Seiten folgen.
    public var hasMore: Bool?

    public init(
        samples: [SampleDTO] = [], workouts: [WorkoutDTO] = [], summaries: [ActivitySummaryDTO] = [],
        ecgRecords: [EcgRecordDTO] = [], deletedUUIDs: [UUID] = [], newAnchor: String? = nil, hasMore: Bool? = nil
    ) {
        self.samples = samples
        self.workouts = workouts
        self.summaries = summaries
        self.ecgRecords = ecgRecords
        self.deletedUUIDs = deletedUUIDs
        self.newAnchor = newAnchor
        self.hasMore = hasMore
    }

    public var itemCount: Int {
        samples.count + workouts.count + summaries.count + ecgRecords.count + deletedUUIDs.count
    }
}

/// Abstraktion über HealthKit, damit die Pipeline ohne Gerät testbar ist.
public protocol HealthDataSource: Sendable {
    /// Katalogtypen (sync und adapter), die auf diesem Gerät abfragbar sind.
    func supportedTypes(in catalog: Catalog) async -> [CatalogType]
    func fetchPage(type: CatalogType, anchor: String?, limit: Int) async throws -> SourcePage
    /// GPS-Punkte der Route eines Workouts (leer, wenn es keine gibt). Nur Punkte mit gültiger Koordinate.
    func fetchRoutePoints(workoutUUID: UUID) async throws -> [RoutePointDTO]
}

extension HealthDataSource {
    public func fetchRoutePoints(workoutUUID: UUID) async throws -> [RoutePointDTO] { [] }
}
