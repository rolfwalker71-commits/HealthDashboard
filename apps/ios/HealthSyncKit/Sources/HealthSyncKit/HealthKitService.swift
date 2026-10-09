#if canImport(HealthKit)
import Foundation
import HealthKit

/// Zuordnung der kanonischen Einheiten-Schlüssel des Katalogs zu HKUnit.
/// Bewusst programmatisch aufgebaut: `HKUnit(from: String)` wirft bei ungültigen Strings ObjC-Exceptions.
public enum UnitMapper {
    public static func unit(for key: String) -> HKUnit? {
        switch key {
        case "count": .count()
        case "count/min": HKUnit.count().unitDivided(by: .minute())
        case "m": .meter()
        case "cm": .meterUnit(with: .centi)
        case "kcal": .kilocalorie()
        case "min": .minute()
        case "ms": .secondUnit(with: .milli)
        case "kg": .gramUnit(with: .kilo)
        case "g": .gram()
        case "mg": .gramUnit(with: .milli)
        case "mcg": .gramUnit(with: .micro)
        case "L": .liter()
        case "mL": .literUnit(with: .milli)
        case "L/min": HKUnit.liter().unitDivided(by: .minute())
        case "percent": .percent()
        case "degC": .degreeCelsius()
        case "mmHg": .millimeterOfMercury()
        case "m/s": HKUnit.meter().unitDivided(by: .second())
        case "W": .watt()
        case "mg/dL": HKUnit.gramUnit(with: .milli).unitDivided(by: .literUnit(with: .deci))
        case "mL/kg/min":
            HKUnit.literUnit(with: .milli).unitDivided(by: HKUnit.gramUnit(with: .kilo).unitMultiplied(by: .minute()))
        case "dBASPL": .decibelAWeightedSoundPressureLevel()
        case "IU": .internationalUnit()
        case "kcal/kg/hr":
            HKUnit.kilocalorie().unitDivided(by: HKUnit.gramUnit(with: .kilo).unitMultiplied(by: .hour()))
        case "uS": .siemenUnit(with: .micro)
        default: nil
        }
    }
}

public enum HealthKitError: Error, Sendable {
    case unavailable
    case unsupportedType
}

public enum AuthorizationRequestState: Sendable {
    /// Es wurde noch nie angefragt (oder neue Typen sind hinzugekommen).
    case shouldRequest
    /// Anfrage wurde gestellt. HealthKit verrät nicht, ob Lesen erlaubt wurde.
    case requested
    case unknown
}

public final class HealthKitService: HealthDataSource, @unchecked Sendable {
    let store = HKHealthStore()
    /// Statistik-Einheiten und Symptomtypen aus dem Katalog (für Workouts und EKG).
    let adapterInfo = AdapterInfo()
    private var observerQueries: [HKObserverQuery] = []
    private let lock = NSLock()

    public init() {}

    public static var isAvailable: Bool { HKHealthStore.isHealthDataAvailable() }

    // MARK: Typen

    /// Löst einen Katalogeintrag auf; `nil`, wenn das SDK/OS den Typ nicht kennt oder die Einheit nicht passt.
    public func sampleType(for type: CatalogType) -> HKSampleType? {
        switch type.kind {
        case "quantity":
            let id = HKQuantityTypeIdentifier(rawValue: type.id)
            guard let t = HKQuantityType.quantityType(forIdentifier: id),
                  let key = type.unit, let unit = UnitMapper.unit(for: key), t.is(compatibleWith: unit)
            else { return nil }
            return t
        case "category":
            return HKCategoryType.categoryType(forIdentifier: HKCategoryTypeIdentifier(rawValue: type.id))
        default:
            return nil
        }
    }

    /// Wie `sampleType(for:)`, zusätzlich für die Adapter (Workouts, Routen, EKG, Aktivitätsringe).
    public func objectType(for type: CatalogType) -> HKObjectType? {
        switch type.kind {
        case "workout": HKObjectType.workoutType()
        case "route": HKSeriesType.workoutRoute()
        case "ecg": HKObjectType.electrocardiogramType()
        case "activity_summary": HKObjectType.activitySummaryType()
        default: sampleType(for: type)
        }
    }

    /// Nur `sync` und `adapter`; `unsupported` und `local_only` werden nie angefragt.
    public func supportedTypes(in catalog: Catalog) async -> [CatalogType] {
        guard Self.isAvailable else { return [] }
        return catalog.importTypes.filter { objectType(for: $0) != nil }
    }

    public func readTypes(in catalog: Catalog) -> Set<HKObjectType> {
        var types = Set(catalog.importTypes.compactMap { objectType(for: $0) })
        // Symptome zu EKG-Aufnahmen liest die App nur, wenn der Nutzer sie ohnehin freigibt.
        types.formUnion(adapterInfo.symptomTypes.map { $0 as HKObjectType })
        return types
    }

    // MARK: Berechtigungen

    /// Nur Lesezugriff; es wird nie geschrieben.
    public func requestAuthorization(catalog: Catalog) async throws {
        guard Self.isAvailable else { throw HealthKitError.unavailable }
        try await store.requestAuthorization(toShare: [], read: readTypes(in: catalog))
    }

    public func authorizationRequestState(catalog: Catalog) async -> AuthorizationRequestState {
        guard Self.isAvailable else { return .unknown }
        do {
            let status = try await store.statusForAuthorizationRequest(toShare: [], read: readTypes(in: catalog))
            switch status {
            case .shouldRequest: return .shouldRequest
            case .unnecessary: return .requested
            default: return .unknown
            }
        } catch {
            return .unknown
        }
    }

    // MARK: Abfrage

    public func fetchPage(type: CatalogType, anchor: String?, limit: Int) async throws -> SourcePage {
        switch type.kind {
        case "workout": return try await fetchWorkouts(anchor: anchor, limit: limit)
        case "ecg": return try await fetchElectrocardiograms(anchor: anchor, limit: limit)
        case "activity_summary": return try await fetchActivitySummaries(anchor: anchor)
        case "route": throw HealthKitError.unsupportedType // Routen laufen mit den Workouts
        default: break
        }
        guard let sampleType = sampleType(for: type) else { throw HealthKitError.unsupportedType }
        let unit = type.unit.flatMap(UnitMapper.unit(for:))
        let predicate: HKSamplePredicate<HKSample> = .sample(type: sampleType)
        let descriptor = HKAnchoredObjectQueryDescriptor(
            predicates: [predicate], anchor: Self.decodeAnchor(anchor), limit: limit
        )
        let result = try await descriptor.result(for: store)
        let samples = result.addedSamples.compactMap { Self.dto(for: $0, unit: unit, unitKey: type.unit) }
        return SourcePage(
            samples: samples, deletedUUIDs: result.deletedObjects.map(\.uuid),
            newAnchor: Self.encodeAnchor(result.newAnchor)
        )
    }

    static func encodeAnchor(_ anchor: HKQueryAnchor) -> String? {
        (try? NSKeyedArchiver.archivedData(withRootObject: anchor, requiringSecureCoding: true))?.base64EncodedString()
    }

    static func decodeAnchor(_ text: String?) -> HKQueryAnchor? {
        guard let text, let data = Data(base64Encoded: text) else { return nil }
        return try? NSKeyedUnarchiver.unarchivedObject(ofClass: HKQueryAnchor.self, from: data)
    }

    /// `unitKey` ist der kanonische Katalogschlüssel. `unit` ist bei Quantity-Typen bereits auf Kompatibilität geprüft (siehe `sampleType(for:)`).
    static func dto(for sample: HKSample, unit: HKUnit?, unitKey: String?) -> SampleDTO? {
        var dto = SampleDTO(
            hkUUID: sample.uuid, start: sample.startDate, end: sample.endDate,
            sourceName: sample.sourceRevision.source.name,
            sourceBundle: sample.sourceRevision.source.bundleIdentifier,
            sourceDevice: sample.device?.name,
            metadata: metadata(sample.metadata)
        )
        if let quantity = sample as? HKQuantitySample {
            guard let unit, quantity.quantity.is(compatibleWith: unit) else { return nil }
            dto.value = quantity.quantity.doubleValue(for: unit)
            dto.unit = unitKey
        } else if let category = sample as? HKCategorySample {
            dto.categoryValue = category.value
        } else {
            return nil
        }
        return dto
    }

    /// Nur einfache Typen (String, Zahl, Bool) werden übernommen.
    static func metadata(_ raw: [String: Any]?) -> [String: MetadataValue]? {
        guard let raw, !raw.isEmpty else { return nil }
        var result: [String: MetadataValue] = [:]
        for (key, value) in raw {
            if let s = value as? String {
                result[key] = .string(String(s.prefix(500)))
            } else if let n = value as? NSNumber {
                if CFGetTypeID(n) == CFBooleanGetTypeID() {
                    result[key] = .bool(n.boolValue)
                } else if CFNumberIsFloatType(n) {
                    result[key] = .double(n.doubleValue)
                } else {
                    result[key] = .int(n.intValue)
                }
            }
        }
        return result.isEmpty ? nil : result
    }

    // MARK: Hintergrundzustellung

    private struct CompletionBox: @unchecked Sendable {
        let call: () -> Void
    }

    /// Registriert Observer-Queries und aktiviert Background Delivery (Fehler werden toleriert).
    /// `onChange` muss `done` genau einmal aufrufen, sobald die Verarbeitung beendet ist.
    public func startObserving(
        catalog: Catalog,
        onChange: @escaping @Sendable (_ typeID: String, _ done: @escaping @Sendable () -> Void) -> Void
    ) {
        guard Self.isAvailable else { return }
        // Beobachtbar sind Samples und damit auch Workouts und EKG; Routen und Ringe folgen mit den Workouts bzw. dem Tageslauf.
        for type in catalog.importTypes where type.kind != "route" && type.kind != "activity_summary" {
            guard let sampleType = objectType(for: type) as? HKSampleType else { continue }
            let query = HKObserverQuery(sampleType: sampleType, predicate: nil) { _, completion, error in
                let box = CompletionBox(call: completion)
                guard error == nil else { box.call(); return }
                onChange(type.id) { box.call() }
            }
            store.execute(query)
            lock.withLock { observerQueries.append(query) }
            store.enableBackgroundDelivery(for: sampleType, frequency: .immediate) { _, _ in }
        }
    }

    public func stopObserving() {
        let queries = lock.withLock { () -> [HKObserverQuery] in
            defer { observerQueries.removeAll() }
            return observerQueries
        }
        queries.forEach(store.stop)
    }
}
#endif
