#if canImport(HealthKit)
import CoreLocation
import Foundation
import HealthKit

/// Aus dem Katalog abgeleitete Hilfsdaten der Adapter.
struct AdapterInfo: @unchecked Sendable {
    struct Quantity {
        let type: HKQuantityType
        let unit: HKUnit
        let unitKey: String
    }

    /// Katalogidentifier -> Quantity-Typ samt Einheit (nur passende Einheiten).
    let quantities: [String: Quantity]
    /// Symptomtypen (Kategorie), die einem EKG zugeordnet sein können.
    let symptomTypes: [HKCategoryType]

    init() {
        guard let catalog = try? Catalog.bundled() else {
            quantities = [:]
            symptomTypes = []
            return
        }
        var map: [String: Quantity] = [:]
        var symptoms: [HKCategoryType] = []
        for t in catalog.syncTypes {
            if t.kind == "quantity",
               let qt = HKQuantityType.quantityType(forIdentifier: HKQuantityTypeIdentifier(rawValue: t.id)),
               let key = t.unit, let unit = UnitMapper.unit(for: key), qt.is(compatibleWith: unit) {
                map[t.id] = Quantity(type: qt, unit: unit, unitKey: key)
            } else if t.kind == "category", t.group == "symptoms",
                      let ct = HKCategoryType.categoryType(forIdentifier: HKCategoryTypeIdentifier(rawValue: t.id)) {
                symptoms.append(ct)
            }
        }
        quantities = map
        symptomTypes = symptoms
    }
}

// MARK: - Zuordnungen (rein, testbar)

extension HealthKitService {
    /// Stabile englische Bezeichner; alles andere ist "other". Die Zahl (`rawValue`) wird immer mitgesendet.
    static func activityName(for type: HKWorkoutActivityType) -> String {
        switch type {
        case .running: "running"
        case .cycling: "cycling"
        case .walking: "walking"
        case .hiking: "hiking"
        case .swimming: "swimming"
        case .traditionalStrengthTraining: "traditionalStrengthTraining"
        case .highIntensityIntervalTraining: "highIntensityIntervalTraining"
        case .rowing: "rowing"
        case .yoga: "yoga"
        case .downhillSkiing: "downhillSkiing"
        default: "other"
        }
    }

    static func ecgClassification(_ value: HKElectrocardiogram.Classification) -> String {
        switch value {
        case .notSet: "notSet"
        case .sinusRhythm: "sinusRhythm"
        case .atrialFibrillation: "atrialFibrillation"
        case .inconclusiveLowHeartRate: "inconclusiveLowHeartRate"
        case .inconclusiveHighHeartRate: "inconclusiveHighHeartRate"
        case .inconclusivePoorReading: "inconclusivePoorReading"
        case .inconclusiveOther: "inconclusiveOther"
        case .unrecognized: "unrecognized"
        @unknown default: "unrecognized"
        }
    }

    /// Nur Punkte mit gültiger Koordinate (`horizontalAccuracy >= 0`); negative Genauigkeiten, Geschwindigkeit
    /// und Kurs bedeuten „ungültig“ und werden weggelassen.
    static func routePoint(_ location: CLLocation) -> RoutePointDTO? {
        guard location.horizontalAccuracy >= 0, CLLocationCoordinate2DIsValid(location.coordinate) else { return nil }
        let hasAltitude = location.verticalAccuracy >= 0
        return RoutePointDTO(
            t: location.timestamp, lat: location.coordinate.latitude, lon: location.coordinate.longitude,
            alt: hasAltitude ? location.altitude : nil, hAcc: location.horizontalAccuracy,
            vAcc: hasAltitude ? location.verticalAccuracy : nil,
            speed: location.speed >= 0 ? location.speed : nil, course: location.course >= 0 ? location.course : nil
        )
    }

    private static let distanceIdentifiers: Set<String> = [
        "HKQuantityTypeIdentifierDistanceWalkingRunning", "HKQuantityTypeIdentifierDistanceCycling",
        "HKQuantityTypeIdentifierDistanceSwimming", "HKQuantityTypeIdentifierDistanceWheelchair",
        "HKQuantityTypeIdentifierDistanceDownhillSnowSports", "HKQuantityTypeIdentifierDistanceCrossCountrySkiing",
        "HKQuantityTypeIdentifierDistancePaddleSports", "HKQuantityTypeIdentifierDistanceRowing",
        "HKQuantityTypeIdentifierDistanceSkatingSports",
    ]

    static func workoutDTO(for workout: HKWorkout, info: AdapterInfo) -> WorkoutDTO {
        var statistics: [StatisticDTO] = []
        var distance: Double?
        var energy: Double?
        var avgHR: Double?
        var maxHR: Double?
        let kcal = HKUnit.kilocalorie()
        let bpm = HKUnit.count().unitDivided(by: .minute())

        for (type, stat) in workout.allStatistics.sorted(by: { $0.key.identifier < $1.key.identifier }) {
            let id = type.identifier
            if distanceIdentifiers.contains(id), type.is(compatibleWith: .meter()),
               let m = stat.sumQuantity()?.doubleValue(for: .meter()), m > (distance ?? 0) {
                distance = m
            }
            if id == HKQuantityTypeIdentifier.activeEnergyBurned.rawValue, type.is(compatibleWith: kcal) {
                energy = stat.sumQuantity()?.doubleValue(for: kcal)
            }
            if id == HKQuantityTypeIdentifier.heartRate.rawValue, type.is(compatibleWith: bpm) {
                avgHR = stat.averageQuantity()?.doubleValue(for: bpm)
                maxHR = stat.maximumQuantity()?.doubleValue(for: bpm)
            }
            // Katalog-Einheit je Typ (z. B. count/min); unbekannte Typen werden nicht übertragen.
            guard let q = info.quantities[id] else { continue }
            var dto = StatisticDTO(type: id, unit: q.unitKey)
            if type.aggregationStyle == .cumulative {
                dto.sum = stat.sumQuantity()?.doubleValue(for: q.unit)
            } else {
                dto.avg = stat.averageQuantity()?.doubleValue(for: q.unit)
                dto.min = stat.minimumQuantity()?.doubleValue(for: q.unit)
                dto.max = stat.maximumQuantity()?.doubleValue(for: q.unit)
            }
            if dto.sum != nil || dto.avg != nil || dto.min != nil || dto.max != nil { statistics.append(dto) }
        }

        let ascended = (workout.metadata?[HKMetadataKeyElevationAscended] as? HKQuantity)
            .flatMap { $0.is(compatibleWith: .meter()) ? $0.doubleValue(for: .meter()) : nil }
        let indoor = (workout.metadata?[HKMetadataKeyIndoorWorkout] as? NSNumber)?.boolValue

        return WorkoutDTO(
            hkUUID: workout.uuid, activityType: Int(workout.workoutActivityType.rawValue),
            activityName: activityName(for: workout.workoutActivityType), start: workout.startDate,
            end: workout.endDate, durationS: workout.duration, distanceM: distance, energyKcal: energy,
            elevationGainM: ascended, avgHR: avgHR, maxHR: maxHR, indoor: indoor,
            sourceName: workout.sourceRevision.source.name, sourceDevice: workout.device?.name,
            metadata: metadata(workout.metadata), statistics: Array(statistics.prefix(60))
        )
    }

    static func summaryDTO(for summary: HKActivitySummary, calendar: Calendar) -> ActivitySummaryDTO? {
        guard let c = summary.dateComponents(for: calendar) as DateComponents?,
              let year = c.year, let month = c.month, let day = c.day else { return nil }
        return ActivitySummaryDTO(
            day: ActivityPlanner.format(year: year, month: month, day: day),
            activeEnergyKcal: summary.activeEnergyBurned.doubleValue(for: .kilocalorie()),
            activeEnergyGoal: summary.activeEnergyBurnedGoal.doubleValue(for: .kilocalorie()),
            exerciseMin: summary.appleExerciseTime.doubleValue(for: .minute()),
            exerciseGoal: summary.exerciseTimeGoal?.doubleValue(for: .minute()),
            standHours: summary.appleStandHours.doubleValue(for: .count()),
            standGoal: summary.standHoursGoal?.doubleValue(for: .count())
        )
    }
}

// MARK: - Abfragen

extension HealthKitService {
    func fetchWorkouts(anchor: String?, limit: Int) async throws -> SourcePage {
        let descriptor = HKAnchoredObjectQueryDescriptor(
            predicates: [.workout()], anchor: Self.decodeAnchor(anchor), limit: limit
        )
        let result = try await descriptor.result(for: store)
        return SourcePage(
            workouts: result.addedSamples.map { Self.workoutDTO(for: $0, info: adapterInfo) },
            deletedUUIDs: result.deletedObjects.map(\.uuid), newAnchor: Self.encodeAnchor(result.newAnchor)
        )
    }

    func fetchElectrocardiograms(anchor: String?, limit: Int) async throws -> SourcePage {
        let descriptor = HKAnchoredObjectQueryDescriptor(
            predicates: [.electrocardiogram()], anchor: Self.decodeAnchor(anchor), limit: limit
        )
        let result = try await descriptor.result(for: store)
        var records: [EcgRecordDTO] = []
        for ecg in result.addedSamples {
            try Task.checkCancellation()
            records.append(try await ecgRecord(for: ecg))
        }
        return SourcePage(
            ecgRecords: records, deletedUUIDs: result.deletedObjects.map(\.uuid),
            newAnchor: Self.encodeAnchor(result.newAnchor)
        )
    }

    /// Rohdaten eines EKG (Spannungen in Mikrovolt). Nichts wird interpretiert.
    private func ecgRecord(for ecg: HKElectrocardiogram) async throws -> EcgRecordDTO {
        var volts: [Double] = []
        volts.reserveCapacity(max(ecg.numberOfVoltageMeasurements, 0))
        let microvolt = HKUnit.voltUnit(with: .micro)
        for try await measurement in HKElectrocardiogramQueryDescriptor(ecg).results(for: store) {
            if let q = measurement.quantity(for: .appleWatchSimilarToLeadI) { volts.append(q.doubleValue(for: microvolt)) }
        }
        return EcgRecordDTO(
            hkUUID: ecg.uuid, start: ecg.startDate,
            samplingFrequency: ecg.samplingFrequency?.doubleValue(for: .hertz()),
            classification: Self.ecgClassification(ecg.classification),
            averageHR: ecg.averageHeartRate?.doubleValue(for: HKUnit.count().unitDivided(by: .minute())),
            symptoms: try await symptoms(for: ecg), voltagesUV: EcgRecordDTO.limited(voltages: volts)
        )
    }

    /// Symptome, die der Nutzer dem EKG zugeordnet hat (nur Typen, die lesbar freigegeben sind).
    private func symptoms(for ecg: HKElectrocardiogram) async throws -> [String] {
        guard ecg.symptomsStatus == .present else { return [] }
        let association = HKQuery.predicateForObjectsAssociated(electrocardiogram: ecg)
        var names: Set<String> = []
        for type in adapterInfo.symptomTypes {
            let query = HKSampleQueryDescriptor(
                predicates: [.categorySample(type: type, predicate: association)], sortDescriptors: [], limit: 1
            )
            if let found = try? await query.result(for: store), !found.isEmpty {
                names.insert(type.identifier.replacingOccurrences(of: "HKCategoryTypeIdentifier", with: ""))
            }
        }
        return Array(names.sorted().prefix(20))
    }

    func fetchActivitySummaries(anchor: String?) async throws -> SourcePage {
        let calendar = Calendar.current
        return try await ActivityPlanner.page(anchor: anchor, today: Date(), calendar: calendar) { from, to in
            try await self.activitySummaries(from: from, to: to, calendar: calendar)
        }
    }

    private func activitySummaries(from: String, to: String, calendar: Calendar) async throws -> [ActivitySummaryDTO] {
        func components(_ day: String) -> DateComponents? {
            let p = day.split(separator: "-").compactMap { Int($0) }
            guard p.count == 3 else { return nil }
            return DateComponents(calendar: calendar, year: p[0], month: p[1], day: p[2])
        }
        guard let start = components(from), let end = components(to) else { return [] }
        let predicate = HKQuery.predicate(forActivitySummariesBetweenStart: start, end: end)
        let summaries = try await HKActivitySummaryQueryDescriptor(predicate: predicate).result(for: store)
        return summaries.compactMap { Self.summaryDTO(for: $0, calendar: calendar) }
    }

    public func fetchRoutePoints(workoutUUID: UUID) async throws -> [RoutePointDTO] {
        let workouts = try await HKSampleQueryDescriptor(
            predicates: [.workout(HKQuery.predicateForObject(with: workoutUUID))], sortDescriptors: [], limit: 1
        ).result(for: store)
        guard let workout = workouts.first else { return [] }
        let routes = try await HKAnchoredObjectQueryDescriptor(
            predicates: [.workoutRoute(HKQuery.predicateForObjects(from: workout))], anchor: nil, limit: HKObjectQueryNoLimit
        ).result(for: store).addedSamples.sorted { $0.startDate < $1.startDate }
        var points: [RoutePointDTO] = []
        for route in routes {
            for try await location in HKWorkoutRouteQueryDescriptor(route).results(for: store) {
                if let point = Self.routePoint(location) { points.append(point) }
            }
        }
        return points
    }
}
#endif
