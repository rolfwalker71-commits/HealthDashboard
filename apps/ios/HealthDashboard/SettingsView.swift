import HealthSyncKit
import SwiftUI

struct SettingsView: View {
    @Environment(AppModel.self) private var model
    @State private var confirmLogout = false
    @State private var confirmClear = false
    @State private var testResult: ConnectionTestResult?

    var body: some View {
        NavigationStack {
            Form {
                serverSection
                languageSection
                syncSection
                diagnosticsSection
                deviceSection
                Section("settings.privacy") { Text("settings.privacy.text").font(.footnote) }
                Section {
                    Button("settings.logout", role: .destructive) { confirmLogout = true }
                }
            }
            .navigationTitle("settings.title")
            .confirmationDialog("settings.logout.title", isPresented: $confirmLogout, titleVisibility: .visible) {
                if model.snapshot.queue.batchCount > 0 {
                    Button("settings.logout.keepQueue", role: .destructive) { Task { await model.logout(clearQueue: false) } }
                    Button("settings.logout.clearQueue", role: .destructive) { Task { await model.logout(clearQueue: true) } }
                } else {
                    Button("settings.logout", role: .destructive) { Task { await model.logout(clearQueue: false) } }
                }
                Button("common.cancel", role: .cancel) {}
            } message: {
                if model.snapshot.queue.batchCount > 0 {
                    Text(model.tr("settings.logout.pending", model.snapshot.queue.batchCount))
                }
            }
            .confirmationDialog("settings.clear.title", isPresented: $confirmClear, titleVisibility: .visible) {
                Button("settings.clear.confirm", role: .destructive) { Task { await model.clearQueueOnly() } }
                Button("common.cancel", role: .cancel) {}
            } message: {
                Text("settings.clear.message")
            }
        }
    }

    private var serverSection: some View {
        Section {
            LabeledContent("settings.server") { Text(model.serverURLString).font(.footnote).lineLimit(1) }
            LabeledContent("settings.account") { Text(model.credentials?.email ?? "–").font(.footnote) }
            Button("login.test") {
                Task { testResult = await model.connectionTest(urlText: model.serverURLString) }
            }
            switch testResult {
            case .ok: Label("login.test.ok", systemImage: "checkmark.circle").foregroundStyle(.green)
            case .failed(let text): Label(text, systemImage: "exclamationmark.triangle").foregroundStyle(.red)
            case nil: EmptyView()
            }
        } header: {
            Text("settings.section.server")
        } footer: {
            Text("settings.server.footer")
        }
    }

    private var languageSection: some View {
        Section("settings.language") {
            Picker("settings.language", selection: Binding(get: { model.language }, set: { model.setLanguage($0) })) {
                Text("settings.language.system").tag(AppLanguage.system)
                Text("settings.language.de").tag(AppLanguage.de)
                Text("settings.language.en").tag(AppLanguage.en)
            }
            .pickerStyle(.segmented)
        }
    }

    private var syncSection: some View {
        Section {
            Toggle("settings.autoSync", isOn: Binding(get: { model.autoSync }, set: { model.setAutoSync($0) }))
            Toggle("settings.wifiOnly", isOn: Binding(get: { model.wifiOnly }, set: { model.setWifiOnly($0) }))
        } header: {
            Text("settings.section.sync")
        } footer: {
            Text("sync.background.note")
        }
    }

    private var diagnosticsSection: some View {
        let snap = model.snapshot
        return Section("settings.section.diagnostics") {
            LabeledContent("diag.version") { Text(AppModel.appVersion) }
            LabeledContent("diag.ios") { Text(UIDevice.current.systemVersion) }
            LabeledContent("diag.catalog") { Text(model.tr("diag.catalog.value", model.catalog.version, model.catalog.types.count)) }
            LabeledContent("diag.types") {
                Text(model.tr("diag.types.value", model.catalog.syncTypes.count, model.catalog.adapterTypes.count, model.catalog.localOnlyTypes.count))
            }
            LabeledContent("diag.queue") { Text(model.tr("sync.queue.value", snap.queue.batchCount, Formatting.bytes(snap.queue.bytes))) }
            LabeledContent("diag.failedAttempts") { Text(Formatting.number(snap.meta.failedAttempts)) }
            LabeledContent("diag.lastError") {
                Text(snap.meta.lastErrorAt.map { "\(Formatting.dateTime($0))" } ?? model.tr("common.none"))
            }
            if let message = snap.meta.lastError {
                Text(message).font(.caption.monospaced()).foregroundStyle(.secondary)
            }
            if snap.queue.batchCount > 0 {
                Button("settings.clear.button", role: .destructive) { confirmClear = true }
            }
        }
    }

    private var deviceSection: some View {
        Section("settings.section.device") {
            LabeledContent("device.name") { Text(AppModel.deviceName) }
            LabeledContent("device.model") { Text(AppModel.modelIdentifier) }
            LabeledContent("device.id") {
                Text(model.currentDeviceID.map { String($0.uuidString.prefix(8)) } ?? "–").font(.footnote.monospaced())
            }
            LabeledContent("device.health") {
                Text(model.healthDataAvailable ? model.tr("common.yes") : model.tr("common.no"))
            }
        }
    }
}
