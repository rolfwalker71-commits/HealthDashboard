import Foundation
import Security

/// Ablage kleiner Geheimnisse (Tokens). Produktiv Keychain, in Tests im Speicher.
public protocol SecretStore: Sendable {
    func get(_ key: String) throws -> Data?
    func set(_ data: Data, for key: String) throws
    func remove(_ key: String) throws
}

public struct KeychainError: Error, Equatable, Sendable {
    public let status: OSStatus
}

public struct KeychainStore: SecretStore {
    private let service: String

    public init(service: String = "com.rolfwalker.HealthSync") {
        self.service = service
    }

    private func query(_ key: String) -> [String: Any] {
        [
            kSecClass as String: kSecClassGenericPassword,
            kSecAttrService as String: service,
            kSecAttrAccount as String: key,
        ]
    }

    public func get(_ key: String) throws -> Data? {
        var q = query(key)
        q[kSecReturnData as String] = true
        q[kSecMatchLimit as String] = kSecMatchLimitOne
        var result: AnyObject?
        let status = SecItemCopyMatching(q as CFDictionary, &result)
        if status == errSecItemNotFound { return nil }
        guard status == errSecSuccess else { throw KeychainError(status: status) }
        return result as? Data
    }

    public func set(_ data: Data, for key: String) throws {
        let update = [kSecValueData as String: data]
        let status = SecItemUpdate(query(key) as CFDictionary, update as CFDictionary)
        if status == errSecSuccess { return }
        guard status == errSecItemNotFound else { throw KeychainError(status: status) }
        var add = query(key)
        add[kSecValueData as String] = data
        // Nach dem ersten Entsperren lesbar, damit Hintergrund-Synchronisation funktioniert.
        add[kSecAttrAccessible as String] = kSecAttrAccessibleAfterFirstUnlockThisDeviceOnly
        let addStatus = SecItemAdd(add as CFDictionary, nil)
        guard addStatus == errSecSuccess else { throw KeychainError(status: addStatus) }
    }

    public func remove(_ key: String) throws {
        let status = SecItemDelete(query(key) as CFDictionary)
        guard status == errSecSuccess || status == errSecItemNotFound else {
            throw KeychainError(status: status)
        }
    }
}

public final class InMemorySecretStore: SecretStore, @unchecked Sendable {
    private let lock = NSLock()
    private var items: [String: Data] = [:]

    public init() {}

    public func get(_ key: String) throws -> Data? {
        lock.withLock { items[key] }
    }

    public func set(_ data: Data, for key: String) throws {
        lock.withLock { items[key] = data }
    }

    public func remove(_ key: String) throws {
        lock.withLock { _ = items.removeValue(forKey: key) }
    }
}

/// Zugangsdaten der Anmeldung (liegen nur im Keychain).
public struct Credentials: Codable, Sendable, Equatable {
    public var accessToken: String
    public var refreshToken: String
    public var deviceID: UUID?
    public var email: String

    public init(accessToken: String, refreshToken: String, deviceID: UUID?, email: String) {
        self.accessToken = accessToken
        self.refreshToken = refreshToken
        self.deviceID = deviceID
        self.email = email
    }
}

public struct CredentialStore: Sendable {
    private let secrets: any SecretStore
    private static let key = "credentials"

    public init(secrets: any SecretStore) {
        self.secrets = secrets
    }

    public func load() -> Credentials? {
        guard let data = try? secrets.get(Self.key) else { return nil }
        return try? JSONDecoder().decode(Credentials.self, from: data)
    }

    public func save(_ credentials: Credentials) throws {
        try secrets.set(JSONEncoder().encode(credentials), for: Self.key)
    }

    public func clear() {
        try? secrets.remove(Self.key)
    }
}
