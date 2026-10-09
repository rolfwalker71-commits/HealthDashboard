import Network

/// Meldet Änderungen der Netzwerkverbindung.
final class NetworkMonitor: @unchecked Sendable {
    struct Status: Sendable {
        var isOnline: Bool
        var isWifi: Bool
    }

    private let monitor = NWPathMonitor()
    private let queue = DispatchQueue(label: "healthsync.network")

    func start(_ onChange: @escaping @Sendable (Status) -> Void) {
        monitor.pathUpdateHandler = { path in
            onChange(Status(
                isOnline: path.status == .satisfied,
                isWifi: path.usesInterfaceType(.wifi) || path.usesInterfaceType(.wiredEthernet)
            ))
        }
        monitor.start(queue: queue)
    }
}
