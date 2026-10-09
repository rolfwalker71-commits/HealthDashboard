import Foundation

// MARK: - Auth

public struct DeviceInfo: Codable, Sendable, Equatable {
    public var name: String
    public var platform: String
    public var model: String?
    public var appVersion: String?

    public init(name: String, platform: String = "ios", model: String? = nil, appVersion: String? = nil) {
        self.name = name
        self.platform = platform
        self.model = model
        self.appVersion = appVersion
    }

    enum CodingKeys: String, CodingKey {
        case name, platform, model
        case appVersion = "app_version"
    }
}

struct LoginRequest: Codable {
    let email: String
    let password: String
    let device: DeviceInfo
}

struct RefreshRequest: Codable {
    let refreshToken: String
    enum CodingKeys: String, CodingKey { case refreshToken = "refresh_token" }
}

public struct TokenResponse: Codable, Sendable, Equatable {
    public let accessToken: String
    public let refreshToken: String
    public let expiresIn: Int
    public let deviceID: UUID?

    enum CodingKeys: String, CodingKey {
        case accessToken = "access_token"
        case refreshToken = "refresh_token"
        case expiresIn = "expires_in"
        case deviceID = "device_id"
    }
}

// MARK: - Konto und Geräte

public struct UserDTO: Codable, Sendable, Equatable {
    public let id: UUID
    public let email: String
    public let displayName: String
    public let role: String

    enum CodingKeys: String, CodingKey {
        case id, email, role
        case displayName = "display_name"
    }
}

public struct DeviceDTO: Codable, Sendable, Equatable, Identifiable {
    public let id: UUID
    public let name: String
    public let platform: String
    public let model: String?
    public let appVersion: String?
    public let createdAt: Date
    public let lastSeenAt: Date?
    public let revokedAt: Date?

    enum CodingKeys: String, CodingKey {
        case id, name, platform, model
        case appVersion = "app_version"
        case createdAt = "created_at"
        case lastSeenAt = "last_seen_at"
        case revokedAt = "revoked_at"
    }
}

public struct SessionDTO: Codable, Sendable, Equatable, Identifiable {
    public let chainID: UUID
    public let deviceID: UUID?
    public let userAgent: String?
    public let createdAt: Date
    public let expiresAt: Date

    public var id: UUID { chainID }

    enum CodingKeys: String, CodingKey {
        case chainID = "chain_id"
        case deviceID = "device_id"
        case userAgent = "user_agent"
        case createdAt = "created_at"
        case expiresAt = "expires_at"
    }
}

// MARK: - Synchronisation

/// Metadatenwert: nur einfache Typen (String, Int, Double, Bool).
public enum MetadataValue: Codable, Sendable, Equatable {
    case string(String)
    case int(Int)
    case double(Double)
    case bool(Bool)

    public init(from decoder: Decoder) throws {
        let c = try decoder.singleValueContainer()
        if let v = try? c.decode(Bool.self) { self = .bool(v) }
        else if let v = try? c.decode(Int.self) { self = .int(v) }
        else if let v = try? c.decode(Double.self) { self = .double(v) }
        else { self = .string(try c.decode(String.self)) }
    }

    public func encode(to encoder: Encoder) throws {
        var c = encoder.singleValueContainer()
        switch self {
        case .string(let v): try c.encode(v)
        case .int(let v): try c.encode(v)
        case .double(let v): try c.encode(v)
        case .bool(let v): try c.encode(v)
        }
    }
}

public struct SampleDTO: Codable, Sendable, Equatable {
    public var hkUUID: UUID
    public var start: Date
    public var end: Date
    public var value: Double?
    public var unit: String?
    public var categoryValue: Int?
    public var sourceName: String?
    public var sourceBundle: String?
    public var sourceDevice: String?
    public var metadata: [String: MetadataValue]?

    public init(
        hkUUID: UUID, start: Date, end: Date, value: Double? = nil, unit: String? = nil,
        categoryValue: Int? = nil, sourceName: String? = nil, sourceBundle: String? = nil,
        sourceDevice: String? = nil, metadata: [String: MetadataValue]? = nil
    ) {
        self.hkUUID = hkUUID
        self.start = start
        self.end = end
        self.value = value
        self.unit = unit
        self.categoryValue = categoryValue
        self.sourceName = sourceName
        self.sourceBundle = sourceBundle
        self.sourceDevice = sourceDevice
        self.metadata = metadata
    }

    enum CodingKeys: String, CodingKey {
        case start, end, value, unit, metadata
        case hkUUID = "hk_uuid"
        case categoryValue = "category_value"
        case sourceName = "source_name"
        case sourceBundle = "source_bundle"
        case sourceDevice = "source_device"
    }
}

public struct BatchRequest: Codable, Sendable, Equatable {
    public var batchID: UUID
    public var deviceID: UUID
    public var dataType: String
    public var samples: [SampleDTO]
    public var deletedUUIDs: [UUID]
    public var anchor: String?
    public var historyComplete: Bool

    public init(
        batchID: UUID, deviceID: UUID, dataType: String, samples: [SampleDTO],
        deletedUUIDs: [UUID], anchor: String?, historyComplete: Bool
    ) {
        self.batchID = batchID
        self.deviceID = deviceID
        self.dataType = dataType
        self.samples = samples
        self.deletedUUIDs = deletedUUIDs
        self.anchor = anchor
        self.historyComplete = historyComplete
    }

    enum CodingKeys: String, CodingKey {
        case samples, anchor
        case batchID = "batch_id"
        case deviceID = "device_id"
        case dataType = "data_type"
        case deletedUUIDs = "deleted_uuids"
        case historyComplete = "history_complete"
    }
}

public struct BatchResponse: Codable, Sendable, Equatable {
    public let batchID: UUID
    public let duplicate: Bool
    public let received: Int
    public let inserted: Int
    public let deleted: Int

    public init(batchID: UUID, duplicate: Bool, received: Int, inserted: Int, deleted: Int) {
        self.batchID = batchID
        self.duplicate = duplicate
        self.received = received
        self.inserted = inserted
        self.deleted = deleted
    }

    enum CodingKeys: String, CodingKey {
        case duplicate, received, inserted, deleted
        case batchID = "batch_id"
    }
}

public struct ServerSyncState: Codable, Sendable, Equatable {
    public let dataType: String
    public let anchor: String?
    public let historyComplete: Bool
    public let sampleCount: Int
    public let lastSyncedAt: Date?

    public init(dataType: String, anchor: String?, historyComplete: Bool, sampleCount: Int, lastSyncedAt: Date?) {
        self.dataType = dataType
        self.anchor = anchor
        self.historyComplete = historyComplete
        self.sampleCount = sampleCount
        self.lastSyncedAt = lastSyncedAt
    }

    enum CodingKeys: String, CodingKey {
        case anchor
        case dataType = "data_type"
        case historyComplete = "history_complete"
        case sampleCount = "sample_count"
        case lastSyncedAt = "last_synced_at"
    }
}

struct SyncErrorRequest: Codable {
    let deviceID: UUID?
    let dataType: String?
    let message: String

    enum CodingKeys: String, CodingKey {
        case message
        case deviceID = "device_id"
        case dataType = "data_type"
    }
}

public struct DeviceSyncDTO: Codable, Sendable, Equatable {
    public let deviceID: UUID
    public let name: String
    public let lastSyncedAt: Date?
    public let sampleCount: Int

    enum CodingKeys: String, CodingKey {
        case name
        case deviceID = "device_id"
        case lastSyncedAt = "last_synced_at"
        case sampleCount = "sample_count"
    }
}

public struct SyncStatusDTO: Codable, Sendable, Equatable {
    public let totalSamples: Int
    public let lastSyncedAt: Date?
    public let devices: [DeviceSyncDTO]

    enum CodingKeys: String, CodingKey {
        case devices
        case totalSamples = "total_samples"
        case lastSyncedAt = "last_synced_at"
    }
}
