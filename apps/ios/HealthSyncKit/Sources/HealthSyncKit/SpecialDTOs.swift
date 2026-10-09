import Foundation

// MARK: - Spezialadapter: Wire-Format (snake_case, Zeitstempel ISO 8601 UTC)

/// Statistik eines Workouts zu einem Quantity-Typ.
public struct StatisticDTO: Codable, Sendable, Equatable {
    public var type: String
    public var sum: Double?
    public var avg: Double?
    public var min: Double?
    public var max: Double?
    public var unit: String?

    public init(type: String, sum: Double? = nil, avg: Double? = nil, min: Double? = nil, max: Double? = nil, unit: String? = nil) {
        self.type = type
        self.sum = sum
        self.avg = avg
        self.min = min
        self.max = max
        self.unit = unit
    }
}

public struct WorkoutDTO: Codable, Sendable, Equatable {
    public var hkUUID: UUID
    public var activityType: Int
    public var activityName: String
    public var start: Date
    public var end: Date
    public var durationS: Double
    public var distanceM: Double?
    public var energyKcal: Double?
    public var elevationGainM: Double?
    public var avgHR: Double?
    public var maxHR: Double?
    public var indoor: Bool?
    public var sourceName: String?
    public var sourceDevice: String?
    public var metadata: [String: MetadataValue]?
    public var statistics: [StatisticDTO]

    public init(
        hkUUID: UUID, activityType: Int, activityName: String, start: Date, end: Date, durationS: Double,
        distanceM: Double? = nil, energyKcal: Double? = nil, elevationGainM: Double? = nil,
        avgHR: Double? = nil, maxHR: Double? = nil, indoor: Bool? = nil, sourceName: String? = nil,
        sourceDevice: String? = nil, metadata: [String: MetadataValue]? = nil, statistics: [StatisticDTO] = []
    ) {
        self.hkUUID = hkUUID
        self.activityType = activityType
        self.activityName = activityName
        self.start = start
        self.end = end
        self.durationS = durationS
        self.distanceM = distanceM
        self.energyKcal = energyKcal
        self.elevationGainM = elevationGainM
        self.avgHR = avgHR
        self.maxHR = maxHR
        self.indoor = indoor
        self.sourceName = sourceName
        self.sourceDevice = sourceDevice
        self.metadata = metadata
        self.statistics = statistics
    }

    enum CodingKeys: String, CodingKey {
        case start, end, indoor, metadata, statistics
        case hkUUID = "hk_uuid"
        case activityType = "activity_type"
        case activityName = "activity_name"
        case durationS = "duration_s"
        case distanceM = "distance_m"
        case energyKcal = "energy_kcal"
        case elevationGainM = "elevation_gain_m"
        case avgHR = "avg_hr"
        case maxHR = "max_hr"
        case sourceName = "source_name"
        case sourceDevice = "source_device"
    }
}

/// Ein GPS-Punkt einer Workout-Route. Routen sind besonders sensibel: nie loggen.
public struct RoutePointDTO: Codable, Sendable, Equatable {
    public var t: Date
    public var lat: Double
    public var lon: Double
    public var alt: Double?
    public var hAcc: Double?
    public var vAcc: Double?
    public var speed: Double?
    public var course: Double?

    public init(
        t: Date, lat: Double, lon: Double, alt: Double? = nil, hAcc: Double? = nil,
        vAcc: Double? = nil, speed: Double? = nil, course: Double? = nil
    ) {
        self.t = t
        self.lat = lat
        self.lon = lon
        self.alt = alt
        self.hAcc = hAcc
        self.vAcc = vAcc
        self.speed = speed
        self.course = course
    }

    enum CodingKeys: String, CodingKey {
        case t, lat, lon, alt, speed, course
        case hAcc = "h_acc"
        case vAcc = "v_acc"
    }
}

/// Tageszusammenfassung der Aktivitätsringe; `day` ist der lokale Kalendertag `yyyy-MM-dd`.
public struct ActivitySummaryDTO: Codable, Sendable, Equatable {
    public var day: String
    public var activeEnergyKcal: Double?
    public var activeEnergyGoal: Double?
    public var exerciseMin: Double?
    public var exerciseGoal: Double?
    public var standHours: Double?
    public var standGoal: Double?

    public init(
        day: String, activeEnergyKcal: Double? = nil, activeEnergyGoal: Double? = nil,
        exerciseMin: Double? = nil, exerciseGoal: Double? = nil, standHours: Double? = nil, standGoal: Double? = nil
    ) {
        self.day = day
        self.activeEnergyKcal = activeEnergyKcal
        self.activeEnergyGoal = activeEnergyGoal
        self.exerciseMin = exerciseMin
        self.exerciseGoal = exerciseGoal
        self.standHours = standHours
        self.standGoal = standGoal
    }

    enum CodingKeys: String, CodingKey {
        case day
        case activeEnergyKcal = "active_energy_kcal"
        case activeEnergyGoal = "active_energy_goal"
        case exerciseMin = "exercise_min"
        case exerciseGoal = "exercise_goal"
        case standHours = "stand_hours"
        case standGoal = "stand_goal"
    }
}

/// EKG-Rohdaten. Die App interpretiert nichts; `classification` ist die unveränderte Apple-Einstufung.
public struct EcgRecordDTO: Codable, Sendable, Equatable {
    /// Der Server nimmt höchstens so viele Spannungswerte je EKG.
    public static let maxVoltages = 40_000

    public var hkUUID: UUID
    public var start: Date
    public var samplingFrequency: Double?
    public var classification: String?
    public var averageHR: Double?
    public var symptoms: [String]
    public var voltagesUV: [Double]?

    public init(
        hkUUID: UUID, start: Date, samplingFrequency: Double? = nil, classification: String? = nil,
        averageHR: Double? = nil, symptoms: [String] = [], voltagesUV: [Double]? = nil
    ) {
        self.hkUUID = hkUUID
        self.start = start
        self.samplingFrequency = samplingFrequency
        self.classification = classification
        self.averageHR = averageHR
        self.symptoms = symptoms
        self.voltagesUV = voltagesUV
    }

    enum CodingKeys: String, CodingKey {
        case start, classification, symptoms
        case hkUUID = "hk_uuid"
        case samplingFrequency = "sampling_frequency"
        case averageHR = "average_hr"
        case voltagesUV = "voltages_uv"
    }

    /// Mehr als `maxVoltages` Werte werden nicht abgeschnitten (das verfälschte die Kurve), sondern weggelassen.
    public static func limited(voltages: [Double]) -> [Double]? {
        voltages.count <= maxVoltages ? voltages : nil
    }
}

// MARK: - Anfragen

public struct WorkoutBatchRequest: Codable, Sendable, Equatable {
    public var batchID: UUID
    public var deviceID: UUID
    public var workouts: [WorkoutDTO]
    public var deletedUUIDs: [UUID]
    public var anchor: String?
    public var historyComplete: Bool

    enum CodingKeys: String, CodingKey {
        case workouts, anchor
        case batchID = "batch_id"
        case deviceID = "device_id"
        case deletedUUIDs = "deleted_uuids"
        case historyComplete = "history_complete"
    }
}

public struct RouteChunkRequest: Codable, Sendable, Equatable {
    public var deviceID: UUID
    public var offset: Int
    public var points: [RoutePointDTO]

    enum CodingKeys: String, CodingKey {
        case offset, points
        case deviceID = "device_id"
    }
}

public struct RouteChunkResponse: Codable, Sendable, Equatable {
    public let pointCount: Int?
    enum CodingKeys: String, CodingKey { case pointCount = "point_count" }
    public init(pointCount: Int?) { self.pointCount = pointCount }
}

public struct ActivityBatchRequest: Codable, Sendable, Equatable {
    public var batchID: UUID
    public var deviceID: UUID
    public var summaries: [ActivitySummaryDTO]
    public var anchor: String?
    public var historyComplete: Bool

    enum CodingKeys: String, CodingKey {
        case summaries, anchor
        case batchID = "batch_id"
        case deviceID = "device_id"
        case historyComplete = "history_complete"
    }
}

public struct EcgBatchRequest: Codable, Sendable, Equatable {
    public var batchID: UUID
    public var deviceID: UUID
    public var records: [EcgRecordDTO]
    public var deletedUUIDs: [UUID]
    public var anchor: String?
    public var historyComplete: Bool

    enum CodingKeys: String, CodingKey {
        case records, anchor
        case batchID = "batch_id"
        case deviceID = "device_id"
        case deletedUUIDs = "deleted_uuids"
        case historyComplete = "history_complete"
    }
}

// MARK: - Aktivitätszusammenfassungen: Datumsbereiche

/// Bereich, den eine Abfrage der Aktivitätsringe abdeckt.
public struct ActivityRange: Sendable, Equatable {
    public var from: String
    public var to: String
    /// Es folgen weitere Blöcke bis heute.
    public var hasMore: Bool
    /// Letzter vollständiger Tag nach diesem Block (heute zählt nicht, er ist unvollständig).
    public var anchorAfter: String
}

/// Aktivitätszusammenfassungen haben keinen Anchored-Query. Der „Anker“ ist der letzte vollständig
/// bestätigte Tag; gelesen wird ab diesem Tag minus 7 Tage (nachträgliche Änderungen) bis heute.
public enum ActivityPlanner {
    public static let firstDay = "2014-01-01"
    public static let overlapDays = 7
    public static let blockDays = 31

    public static func next(anchor: String?, today: Date, calendar: Calendar) -> ActivityRange {
        let todayDay = calendar.startOfDay(for: today)
        let yesterday = add(-1, to: todayDay, calendar)
        var start = anchor.flatMap { parse($0, calendar) }.map { add(-overlapDays, to: $0, calendar) }
            ?? parse(firstDay, calendar) ?? todayDay
        if start > todayDay { start = todayDay }
        let candidate = add(blockDays - 1, to: start, calendar)
        let end = min(candidate, todayDay)
        let hasMore = end < todayDay
        var after = format(hasMore ? end : yesterday, calendar)
        if let anchor, anchor > after { after = anchor } // der Anker läuft nie rückwärts
        return ActivityRange(from: format(start, calendar), to: format(end, calendar), hasMore: hasMore, anchorAfter: after)
    }

    /// Liest Blöcke, überspringt leere und liefert die erste Seite mit Daten (oder den Schluss).
    public static func page(
        anchor: String?, today: Date, calendar: Calendar,
        query: (_ from: String, _ to: String) async throws -> [ActivitySummaryDTO]
    ) async throws -> SourcePage {
        var current = anchor
        while true {
            try Task.checkCancellation()
            let range = next(anchor: current, today: today, calendar: calendar)
            let found = try await query(range.from, range.to)
            if !found.isEmpty || !range.hasMore {
                return SourcePage(
                    summaries: found.sorted { $0.day < $1.day }, newAnchor: range.anchorAfter, hasMore: range.hasMore
                )
            }
            current = range.anchorAfter
        }
    }

    public static func format(_ date: Date, _ calendar: Calendar) -> String {
        let c = calendar.dateComponents([.year, .month, .day], from: date)
        return String(format: "%04d-%02d-%02d", c.year ?? 0, c.month ?? 0, c.day ?? 0)
    }

    public static func format(year: Int, month: Int, day: Int) -> String {
        String(format: "%04d-%02d-%02d", year, month, day)
    }

    static func parse(_ day: String, _ calendar: Calendar) -> Date? {
        let parts = day.split(separator: "-").compactMap { Int($0) }
        guard parts.count == 3 else { return nil }
        return calendar.date(from: DateComponents(year: parts[0], month: parts[1], day: parts[2]))
    }

    private static func add(_ days: Int, to date: Date, _ calendar: Calendar) -> Date {
        calendar.date(byAdding: .day, value: days, to: date) ?? date
    }
}
