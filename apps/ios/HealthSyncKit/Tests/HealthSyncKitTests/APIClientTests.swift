import Foundation
import Testing
@testable import HealthSyncKit

final class FakeTransport: HTTPTransport, @unchecked Sendable {
    typealias Handler = @Sendable (URLRequest, Int) async throws -> (Int, Data)
    private let lock = NSLock()
    private var _requests: [URLRequest] = []
    private let handler: Handler
    init(_ handler: @escaping Handler) { self.handler = handler }

    var requests: [URLRequest] { lock.withLock { _requests } }

    func send(_ request: URLRequest) async throws -> (Data, HTTPURLResponse) {
        let index = lock.withLock { () -> Int in _requests.append(request); return _requests.count }
        let (status, data) = try await handler(request, index)
        let response = HTTPURLResponse(url: request.url!, statusCode: status, httpVersion: nil, headerFields: nil)!
        return (data, response)
    }
}

func tokenJSON(access: String, refresh: String, device: String? = nil) -> Data {
    var d: [String: Any] = ["access_token": access, "refresh_token": refresh, "token_type": "bearer", "expires_in": 900]
    if let device { d["device_id"] = device }
    return try! JSONSerialization.data(withJSONObject: d)
}

let baseURL = URL(string: "https://health.example.org")!

func makeClient(_ transport: FakeTransport, creds: Credentials? = nil,
                onAuthLost: (@Sendable () -> Void)? = nil) -> (APIClient, CredentialStore) {
    let store = CredentialStore(secrets: InMemorySecretStore())
    if let creds { try! store.save(creds) }
    return (APIClient(serverURL: baseURL, transport: transport, credentialStore: store, onAuthLost: onAuthLost), store)
}

let sampleCreds = Credentials(accessToken: "A1", refreshToken: "R1", deviceID: UUID(), email: "a@b.ch")

@Suite("APIClient")
struct APIClientTests {
    @Test func loginSendsDeviceAndStoresTokens() async throws {
        let deviceID = UUID().uuidString
        let transport = FakeTransport { _, _ in (200, tokenJSON(access: "A", refresh: "R", device: deviceID)) }
        let (client, store) = makeClient(transport)
        let creds = try await client.login(
            email: "a@b.ch", password: "geheim",
            device: DeviceInfo(name: "iPhone", model: "iPhone17,1", appVersion: "1.0 (1)")
        )
        #expect(creds.accessToken == "A")
        #expect(store.load()?.refreshToken == "R")
        #expect(store.load()?.deviceID?.uuidString == deviceID)
        let req = transport.requests[0]
        #expect(req.url?.absoluteString == "https://health.example.org/api/v1/auth/login")
        let body = try JSONSerialization.jsonObject(with: req.httpBody!) as! [String: Any]
        let device = body["device"] as! [String: Any]
        #expect(device["platform"] as? String == "ios")
        #expect(device["app_version"] as? String == "1.0 (1)")
        #expect(body["email"] as? String == "a@b.ch")
    }

    @Test func wrongPasswordSurfacesServerDetail() async throws {
        let transport = FakeTransport { _, _ in (401, Data(#"{"detail":"E-Mail oder Passwort ist falsch."}"#.utf8)) }
        let (client, store) = makeClient(transport)
        await #expect(throws: APIError.http(status: 401, detail: "E-Mail oder Passwort ist falsch.")) {
            _ = try await client.login(email: "a@b.ch", password: "x", device: DeviceInfo(name: "i"))
        }
        #expect(store.load() == nil)
    }

    @Test func refreshOn401RetriesOnceAndRotatesTokens() async throws {
        let transport = FakeTransport { req, _ in
            let path = req.url!.path
            if path.hasSuffix("/auth/refresh") {
                let body = try JSONSerialization.jsonObject(with: req.httpBody!) as! [String: Any]
                #expect(body["refresh_token"] as? String == "R1")
                return (200, tokenJSON(access: "A2", refresh: "R2"))
            }
            if req.value(forHTTPHeaderField: "Authorization") == "Bearer A2" {
                return (200, Data("[]".utf8))
            }
            return (401, Data(#"{"detail":"abgelaufen"}"#.utf8))
        }
        let (client, store) = makeClient(transport, creds: sampleCreds)
        let devices = try await client.devices()
        #expect(devices.isEmpty)
        #expect(store.load()?.accessToken == "A2")
        #expect(store.load()?.refreshToken == "R2")
        #expect(store.load()?.deviceID == sampleCreds.deviceID) // bleibt erhalten
        #expect(transport.requests.count == 3)
    }

    @Test func parallelUnauthorizedCallsShareOneRefresh() async throws {
        let transport = FakeTransport { req, _ in
            if req.url!.path.hasSuffix("/auth/refresh") {
                try await Task.sleep(for: .milliseconds(100))
                return (200, tokenJSON(access: "A2", refresh: "R2"))
            }
            return req.value(forHTTPHeaderField: "Authorization") == "Bearer A2"
                ? (200, Data("[]".utf8)) : (401, Data())
        }
        let (client, _) = makeClient(transport, creds: sampleCreds)
        async let a = client.devices()
        async let b = client.sessions()
        async let c = client.devices()
        _ = try await (a, b, c)
        let refreshes = transport.requests.filter { $0.url!.path.hasSuffix("/auth/refresh") }
        #expect(refreshes.count == 1)
    }

    @Test func failedRefreshClearsCredentialsAndSignalsAuthLost() async throws {
        let lost = LostFlag()
        let transport = FakeTransport { _, _ in (401, Data()) }
        let (client, store) = makeClient(transport, creds: sampleCreds) { lost.set() }
        await #expect(throws: APIError.unauthorized) { _ = try await client.me() }
        #expect(store.load() == nil)
        #expect(lost.value)
    }

    @Test func secondUnauthorizedAfterSuccessfulRefreshIsNotLooped() async throws {
        let transport = FakeTransport { req, _ in
            req.url!.path.hasSuffix("/auth/refresh") ? (200, tokenJSON(access: "A2", refresh: "R2")) : (401, Data())
        }
        let (client, _) = makeClient(transport, creds: sampleCreds)
        await #expect(throws: APIError.unauthorized) { _ = try await client.devices() }
        #expect(transport.requests.count == 3) // Anfrage, Refresh, genau ein Retry
    }

    @Test func networkFailureMapsToOfflineAndKeepsCredentials() async throws {
        let transport = FakeTransport { _, _ in throw URLError(.notConnectedToInternet) }
        let (client, store) = makeClient(transport, creds: sampleCreds)
        do { _ = try await client.me(); Issue.record("erwartet Fehler") } catch {
            #expect((error as? APIError)?.isOffline == true)
        }
        #expect(store.load() != nil)
    }

    @Test func missingCredentialsMeansUnauthorizedWithoutRequest() async throws {
        let transport = FakeTransport { _, _ in (200, Data()) }
        let (client, _) = makeClient(transport)
        await #expect(throws: APIError.unauthorized) { _ = try await client.me() }
        #expect(transport.requests.isEmpty)
    }

    @Test func deleteReturnsNoContent() async throws {
        let transport = FakeTransport { req, _ in
            #expect(req.httpMethod == "DELETE")
            return (204, Data())
        }
        let (client, _) = makeClient(transport, creds: sampleCreds)
        try await client.deleteDevice(id: UUID())
    }

    @Test func logoutClearsTokensEvenWhenOffline() async throws {
        let transport = FakeTransport { _, _ in throw URLError(.notConnectedToInternet) }
        let (client, store) = makeClient(transport, creds: sampleCreds)
        await client.logout()
        #expect(store.load() == nil)
    }

    @Test func postBatchUsesJSONContract() async throws {
        let transport = FakeTransport { _, _ in
            (200, Data(#"{"batch_id":"00000000-0000-0000-0000-000000000001","duplicate":true,"received":1,"inserted":0,"deleted":0}"#.utf8))
        }
        let (client, _) = makeClient(transport, creds: sampleCreds)
        let batch = BatchRequest(batchID: UUID(), deviceID: UUID(), dataType: "HKQuantityTypeIdentifierHeartRate",
                                 samples: [makeSample(1)], deletedUUIDs: [], anchor: "abc", historyComplete: true)
        let response = try await client.postBatch(batch)
        #expect(response.duplicate)
        let req = transport.requests[0]
        #expect(req.value(forHTTPHeaderField: "Authorization") == "Bearer A1")
        #expect(req.httpMethod == "POST")
    }

    @Test func httpsIsRequiredExceptForLocalHosts() throws {
        #expect(throws: APIError.insecureServerURL) { try ServerURL.validate("http://health.example.org") }
        #expect(throws: APIError.invalidServerURL) { try ServerURL.validate("ftp://x.org") }
        #expect(throws: APIError.invalidServerURL) { try ServerURL.validate("health.example.org") }
        #expect(try ServerURL.validate(" https://health.example.org/ ").absoluteString == "https://health.example.org")
        #expect(try ServerURL.validate("http://localhost:8000").host == "localhost")
        #expect(try ServerURL.validate("http://127.0.0.1:8000").host == "127.0.0.1")
        #expect(try ServerURL.validate("http://mac.local:8000").host == "mac.local")
    }
}

final class LostFlag: @unchecked Sendable {
    private let lock = NSLock()
    private var flag = false
    func set() { lock.withLock { flag = true } }
    var value: Bool { lock.withLock { flag } }
}
