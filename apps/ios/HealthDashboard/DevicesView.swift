import HealthSyncKit
import SwiftUI

struct DevicesView: View {
    @Environment(AppModel.self) private var model
    @State private var deviceToRemove: DeviceDTO?

    var body: some View {
        NavigationStack {
            List {
                if let error = model.devicesError {
                    Section { Label(error, systemImage: "exclamationmark.triangle").foregroundStyle(.red) }
                }
                Section("devices.section.devices") {
                    ForEach(model.devices.filter { $0.revokedAt == nil }) { device in
                        DeviceRow(device: device, isCurrent: device.id == model.currentDeviceID)
                            .swipeActions {
                                Button("devices.deregister", role: .destructive) { deviceToRemove = device }
                            }
                    }
                    if model.devices.isEmpty && !model.isLoadingDevices { Text("devices.empty").foregroundStyle(.secondary) }
                }
                Section {
                    ForEach(model.sessions) { session in
                        SessionRow(session: session, isCurrent: session.deviceID == model.currentDeviceID)
                    }
                } header: {
                    Text("devices.section.sessions")
                } footer: {
                    Text("devices.sessions.footer")
                }
            }
            .navigationTitle("devices.title")
            .overlay { if model.isLoadingDevices && model.devices.isEmpty { ProgressView() } }
            .task { await model.loadDevices() }
            .refreshable { await model.loadDevices() }
            .confirmationDialog(
                deviceToRemove.map { $0.id == model.currentDeviceID ? model.tr("devices.confirm.current") : model.tr("devices.confirm.other", $0.name) } ?? "",
                isPresented: Binding(get: { deviceToRemove != nil }, set: { if !$0 { deviceToRemove = nil } }),
                titleVisibility: .visible
            ) {
                Button("devices.deregister", role: .destructive) {
                    if let device = deviceToRemove { Task { await model.deregister(device) } }
                    deviceToRemove = nil
                }
                Button("common.cancel", role: .cancel) { deviceToRemove = nil }
            }
        }
    }
}

private struct DeviceRow: View {
    @Environment(AppModel.self) private var model
    let device: DeviceDTO
    let isCurrent: Bool

    var body: some View {
        VStack(alignment: .leading, spacing: 2) {
            HStack {
                Text(device.name).font(.headline)
                if isCurrent {
                    Text("devices.current").font(.caption2).padding(.horizontal, 6).padding(.vertical, 2)
                        .background(.tint.opacity(0.15), in: Capsule())
                }
            }
            Text(model.tr("devices.lastSync", (model.deviceLastSync[device.id] ?? device.lastSeenAt).map(Formatting.dateTime) ?? model.tr("common.never")))
                .font(.caption).foregroundStyle(.secondary)
            if let m = device.model {
                Text("\(m) · \(device.appVersion ?? "")").font(.caption2).foregroundStyle(.secondary)
            }
        }
    }
}

private struct SessionRow: View {
    @Environment(AppModel.self) private var model
    let session: SessionDTO
    let isCurrent: Bool

    var body: some View {
        HStack {
            VStack(alignment: .leading, spacing: 2) {
                Text(session.userAgent?.isEmpty == false ? session.userAgent! : model.tr("devices.session.unknown"))
                    .font(.subheadline).lineLimit(2)
                Text(model.tr("devices.session.since", Formatting.dateTime(session.createdAt)))
                    .font(.caption).foregroundStyle(.secondary)
            }
            Spacer()
            if isCurrent {
                Text("devices.current").font(.caption2).foregroundStyle(.secondary)
            } else {
                Button("devices.session.revoke", role: .destructive) { Task { await model.revoke(session) } }
                    .font(.caption).buttonStyle(.bordered)
            }
        }
    }
}
