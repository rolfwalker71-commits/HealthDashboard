import Foundation

/// Wie ein Katalogeintrag behandelt wird.
public enum SyncMode: String, Codable, Sendable {
    /// Wird importiert (Quantity und Category).
    case sync
    /// Spezialadapter mit eigenem Upload (Workouts, Routen, EKG, Aktivitätsringe).
    case adapter
    /// In Version 1 nicht unterstützt: wird weder angefragt noch übertragen.
    case unsupported
    /// Klinische Daten: bleiben auf dem Gerät.
    case localOnly = "local_only"
}

/// Katalog-Identifier der Spezialadapter (zugleich Schlüssel für Anker und Status).
public enum AdapterID {
    public static let workout = "HKWorkoutType"
    public static let route = "HKWorkoutRoute"
    public static let ecg = "HKElectrocardiogramType"
    public static let activitySummary = "HKActivitySummaryType"
}

public struct LocalizedName: Codable, Sendable, Hashable {
    public let de: String
    public let en: String
}

public struct CatalogType: Codable, Sendable, Identifiable, Hashable {
    public let id: String
    public let kind: String
    public let group: String
    public let unit: String?
    public let aggregation: String
    public let sync: SyncMode
    public let sensitive: Bool
    public let name: LocalizedName
    public let note: String?
    /// Plattformen, die den Typ liefern; fehlt in älteren Katalogen.
    public var platforms: [String]? = nil

    /// Nur Android-Typen (z. B. HRV als RMSSD) gehören nicht in die iOS-App.
    var onApple: Bool { platforms?.contains("apple_health") ?? true }

    public func displayName(language: String) -> String {
        language == "de" ? name.de : name.en
    }
}

/// Der Datenkatalog (Kopie von packages/health-catalog/catalog.json).
public struct Catalog: Codable, Sendable {
    public let version: Int
    public let note: String?
    public let units: [String]
    public let types: [CatalogType]

    public static func decode(from data: Data) throws -> Catalog {
        try JSONDecoder().decode(Catalog.self, from: data)
    }

    /// Lädt die mit dem Package gebündelte Kopie (funktioniert offline).
    public static func bundled() throws -> Catalog {
        guard let url = Bundle.module.url(forResource: "catalog", withExtension: "json") else {
            throw CocoaError(.fileNoSuchFile)
        }
        return try decode(from: Data(contentsOf: url))
    }

    public var syncTypes: [CatalogType] { types.filter { $0.sync == .sync && $0.onApple } }
    public var adapterTypes: [CatalogType] { types.filter { $0.sync == .adapter } }
    public var unsupportedTypes: [CatalogType] { types.filter { $0.sync == .unsupported } }
    /// Alles, was die Pipeline überträgt: gewöhnliche Typen und Adapter.
    public var importTypes: [CatalogType] { types.filter { ($0.sync == .sync || $0.sync == .adapter) && $0.onApple } }
    public var localOnlyTypes: [CatalogType] { types.filter { $0.sync == .localOnly } }

    public func type(id: String) -> CatalogType? { types.first { $0.id == id } }

    /// Gruppen in der Reihenfolge ihres ersten Auftretens.
    public var groups: [String] {
        var seen = Set<String>()
        return types.map(\.group).filter { seen.insert($0).inserted }
    }

    public func types(inGroup group: String) -> [CatalogType] {
        types.filter { $0.group == group && $0.onApple }
    }
}
