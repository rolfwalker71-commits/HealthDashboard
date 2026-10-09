import Foundation

public enum APIError: Error, Equatable, Sendable {
    case invalidServerURL
    case insecureServerURL
    /// Keine Verbindung oder Server nicht erreichbar.
    case offline(String)
    /// Nicht angemeldet oder Sitzung abgelaufen (Refresh fehlgeschlagen).
    case unauthorized
    case http(status: Int, detail: String?)
    case decoding

    public var isOffline: Bool { if case .offline = self { true } else { false } }

    /// Kurze technische Beschreibung ohne Nutzdaten.
    public var technicalMessage: String {
        switch self {
        case .invalidServerURL: "invalid server url"
        case .insecureServerURL: "insecure server url"
        case .offline(let m): "network: \(m)"
        case .unauthorized: "unauthorized"
        case .http(let status, _): "http \(status)"
        case .decoding: "decoding failed"
        }
    }
}

public protocol HTTPTransport: Sendable {
    func send(_ request: URLRequest) async throws -> (Data, HTTPURLResponse)
}

extension URLSession: HTTPTransport {
    public func send(_ request: URLRequest) async throws -> (Data, HTTPURLResponse) {
        let (data, response) = try await self.data(for: request)
        guard let http = response as? HTTPURLResponse else { throw URLError(.badServerResponse) }
        return (data, http)
    }
}

/// Prüft und normalisiert die Serveradresse. HTTPS ist Pflicht, ausser für lokale Testadressen.
public enum ServerURL {
    public static func validate(_ text: String) throws -> URL {
        var trimmed = text.trimmingCharacters(in: .whitespacesAndNewlines)
        while trimmed.hasSuffix("/") { trimmed.removeLast() }
        guard let url = URL(string: trimmed), let scheme = url.scheme?.lowercased(),
              let host = url.host?.lowercased(), !host.isEmpty, url.query == nil, url.fragment == nil
        else { throw APIError.invalidServerURL }
        switch scheme {
        case "https": return url
        case "http":
            guard isLocal(host) else { throw APIError.insecureServerURL }
            return url
        default: throw APIError.invalidServerURL
        }
    }

    static func isLocal(_ host: String) -> Bool {
        host == "localhost" || host == "127.0.0.1" || host == "::1" || host.hasSuffix(".local")
    }
}

/// Teil der API, den die Synchronisation braucht (in Tests ersetzbar).
public protocol SyncAPI: Sendable {
    func postBatch(_ batch: BatchRequest) async throws -> BatchResponse
    func postWorkouts(_ batch: WorkoutBatchRequest) async throws -> BatchResponse
    /// Ein Block einer Workout-Route (idempotent über `offset`).
    func postRouteChunk(workoutUUID: UUID, _ chunk: RouteChunkRequest) async throws -> RouteChunkResponse
    func postActivitySummaries(_ batch: ActivityBatchRequest) async throws -> BatchResponse
    func postEcg(_ batch: EcgBatchRequest) async throws -> BatchResponse
    func syncState(deviceID: UUID) async throws -> [ServerSyncState]
    func reportError(deviceID: UUID?, dataType: String?, message: String) async
}

public actor APIClient: SyncAPI {
    private let root: URL
    private let transport: any HTTPTransport
    private let credentialStore: CredentialStore
    private let onAuthLost: (@Sendable () -> Void)?
    private var refreshTask: Task<Credentials, Error>?

    public init(
        serverURL: URL, transport: any HTTPTransport = URLSession.shared,
        credentialStore: CredentialStore, onAuthLost: (@Sendable () -> Void)? = nil
    ) {
        self.root = serverURL
        self.transport = transport
        self.credentialStore = credentialStore
        self.onAuthLost = onAuthLost
    }

    // MARK: Öffentliche Aufrufe

    /// Verbindungstest ohne Anmeldung.
    public func health() async throws {
        _ = try await execute(request("api/health", method: "GET"))
    }

    public func login(email: String, password: String, device: DeviceInfo) async throws -> Credentials {
        let body = LoginRequest(email: email, password: password, device: device)
        let (data, _) = try await execute(request("api/v1/auth/login", method: "POST", body: body))
        let tokens: TokenResponse = try decode(data)
        let credentials = Credentials(
            accessToken: tokens.accessToken, refreshToken: tokens.refreshToken,
            deviceID: tokens.deviceID, email: email
        )
        try credentialStore.save(credentials)
        return credentials
    }

    /// Meldet serverseitig ab (best effort) und löscht die lokalen Tokens.
    public func logout() async {
        if let credentials = credentialStore.load() {
            let body = RefreshRequest(refreshToken: credentials.refreshToken)
            if let req = try? request("api/v1/auth/logout", method: "POST", body: body) {
                _ = try? await execute(req)
            }
        }
        credentialStore.clear()
    }

    public func me() async throws -> UserDTO { try await authorized(path: "api/v1/me") }
    public func devices() async throws -> [DeviceDTO] { try await authorized(path: "api/v1/me/devices") }
    public func sessions() async throws -> [SessionDTO] { try await authorized(path: "api/v1/me/sessions") }
    public func syncStatus() async throws -> SyncStatusDTO { try await authorized(path: "api/v1/sync/status") }

    public func deleteDevice(id: UUID) async throws {
        let _: Empty = try await authorized(path: "api/v1/me/devices/\(id.uuidString)", method: "DELETE")
    }

    public func revokeSession(chainID: UUID) async throws {
        let _: Empty = try await authorized(path: "api/v1/me/sessions/\(chainID.uuidString)", method: "DELETE")
    }

    public func catalog() async throws -> Catalog { try await authorized(path: "api/v1/sync/catalog") }

    // MARK: SyncAPI

    public func postBatch(_ batch: BatchRequest) async throws -> BatchResponse {
        try await authorized(path: "api/v1/sync/batches", method: "POST", body: batch)
    }

    public func postWorkouts(_ batch: WorkoutBatchRequest) async throws -> BatchResponse {
        try await authorized(path: "api/v1/sync/workouts", method: "POST", body: batch)
    }

    public func postRouteChunk(workoutUUID: UUID, _ chunk: RouteChunkRequest) async throws -> RouteChunkResponse {
        try await authorized(
            path: "api/v1/sync/workouts/\(workoutUUID.uuidString.lowercased())/route", method: "POST", body: chunk
        )
    }

    public func postActivitySummaries(_ batch: ActivityBatchRequest) async throws -> BatchResponse {
        try await authorized(path: "api/v1/sync/activity-summaries", method: "POST", body: batch)
    }

    public func postEcg(_ batch: EcgBatchRequest) async throws -> BatchResponse {
        try await authorized(path: "api/v1/sync/ecg", method: "POST", body: batch)
    }

    public func syncState(deviceID: UUID) async throws -> [ServerSyncState] {
        try await authorized(path: "api/v1/sync/state", query: [URLQueryItem(name: "device_id", value: deviceID.uuidString)])
    }

    public func reportError(deviceID: UUID?, dataType: String?, message: String) async {
        let body = SyncErrorRequest(deviceID: deviceID, dataType: dataType, message: String(message.prefix(500)))
        let _: Empty? = try? await authorized(path: "api/v1/sync/errors", method: "POST", body: body)
    }

    // MARK: Intern

    private struct Empty: Codable {}

    private func request(
        _ path: String, method: String, query: [URLQueryItem] = [], body: (any Encodable)? = nil
    ) throws -> URLRequest {
        guard var components = URLComponents(url: root.appendingPathComponent(path), resolvingAgainstBaseURL: false)
        else { throw APIError.invalidServerURL }
        if !query.isEmpty { components.queryItems = query }
        guard let url = components.url else { throw APIError.invalidServerURL }
        var req = URLRequest(url: url, timeoutInterval: 60)
        req.httpMethod = method
        req.setValue("application/json", forHTTPHeaderField: "Accept")
        if let body {
            req.httpBody = try JSONCoding.encoder().encode(body)
            req.setValue("application/json", forHTTPHeaderField: "Content-Type")
        }
        return req
    }

    private func execute(_ req: URLRequest) async throws -> (Data, HTTPURLResponse) {
        let data: Data
        let response: HTTPURLResponse
        do {
            (data, response) = try await transport.send(req)
        } catch is CancellationError {
            throw CancellationError()
        } catch let error as URLError where error.code == .cancelled {
            throw CancellationError()
        } catch {
            throw APIError.offline((error as? URLError).map { "\($0.code.rawValue)" } ?? "error")
        }
        guard (200..<300).contains(response.statusCode) else {
            throw APIError.http(status: response.statusCode, detail: Self.detail(from: data))
        }
        return (data, response)
    }

    private static func detail(from data: Data) -> String? {
        guard let object = try? JSONSerialization.jsonObject(with: data) as? [String: Any] else { return nil }
        return object["detail"] as? String
    }

    private func decode<T: Decodable>(_ data: Data) throws -> T {
        if data.isEmpty, let empty = Empty() as? T { return empty }
        do { return try JSONCoding.decoder().decode(T.self, from: data) } catch { throw APIError.decoding }
    }

    /// Authentifizierter Aufruf; bei 401 genau ein Refresh und ein Retry.
    private func authorized<T: Decodable>(
        path: String, method: String = "GET", query: [URLQueryItem] = [], body: (any Encodable)? = nil
    ) async throws -> T {
        guard let credentials = credentialStore.load() else { throw APIError.unauthorized }
        do {
            return try await send(path, method, query, body, token: credentials.accessToken)
        } catch APIError.http(status: 401, _) {
            let fresh = try await refreshCredentials(stale: credentials.accessToken)
            do {
                return try await send(path, method, query, body, token: fresh.accessToken)
            } catch APIError.http(status: 401, _) {
                throw APIError.unauthorized
            }
        }
    }

    private func send<T: Decodable>(
        _ path: String, _ method: String, _ query: [URLQueryItem], _ body: (any Encodable)?, token: String
    ) async throws -> T {
        var req = try request(path, method: method, query: query, body: body)
        req.setValue("Bearer \(token)", forHTTPHeaderField: "Authorization")
        let (data, _) = try await execute(req)
        return try decode(data)
    }

    /// Parallele 401-Antworten teilen sich einen einzigen Refresh (Tokens rotieren).
    private func refreshCredentials(stale: String) async throws -> Credentials {
        if let current = credentialStore.load(), current.accessToken != stale {
            return current // ein anderer Aufruf war schneller
        }
        if let task = refreshTask { return try await task.value }
        let task = Task { try await self.performRefresh() }
        refreshTask = task
        defer { refreshTask = nil }
        return try await task.value
    }

    private func performRefresh() async throws -> Credentials {
        guard let old = credentialStore.load() else { throw APIError.unauthorized }
        do {
            let req = try request("api/v1/auth/refresh", method: "POST", body: RefreshRequest(refreshToken: old.refreshToken))
            let (data, _) = try await execute(req)
            let tokens: TokenResponse = try decode(data)
            var updated = old
            updated.accessToken = tokens.accessToken
            updated.refreshToken = tokens.refreshToken
            try credentialStore.save(updated)
            return updated
        } catch APIError.http(status: 401, _) {
            credentialStore.clear()
            onAuthLost?()
            throw APIError.unauthorized
        }
    }
}
