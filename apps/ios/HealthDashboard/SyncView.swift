import HealthSyncKit
import SwiftUI

struct SyncView: View {
    @Environment(AppModel.self) private var model
    @Environment(\.openURL) private var openURL

    var body: some View {
        NavigationStack {
            List {
                authorizationSection
                analyticsSection
                statusSection
                importSection
                queueSection
                actionsSection
                typesSection
                Section { Text("sync.background.note").font(.footnote).foregroundStyle(.secondary) }
            }
            .navigationTitle("sync.title")
            .refreshable { await model.sync(.manual) }
        }
    }

    // MARK: Abschnitte

    @ViewBuilder private var authorizationSection: some View {
        if model.requestState == .shouldRequest, model.healthDataAvailable {
            Section {
                Text("sync.needsAuth").font(.callout)
                Button("sync.needsAuth.button") { Task { await model.requestHealthAuthorization() } }
                    .buttonStyle(.borderedProminent)
            }
        }
    }

    private var analyticsSection: some View {
        Section {
            Button {
                // Nur die Serveradresse, niemals Tokens oder Zugangsdaten.
                if let url = try? ServerURL.validate(model.serverURLString) { openURL(url) }
            } label: {
                Label("sync.openAnalytics", systemImage: "chart.line.uptrend.xyaxis")
                    .frame(maxWidth: .infinity)
            }
            .buttonStyle(.borderedProminent)
            .listRowInsets(EdgeInsets())
            .listRowBackground(Color.clear)
        }
    }

    private var statusSection: some View {
        let snap = model.snapshot
        return Section("sync.section.status") {
            LabeledContent("sync.connection") {
                switch model.reachability {
                case .reachable: Text("sync.connection.ok")
                case .unreachable: Text("sync.connection.offline").foregroundStyle(.red)
                case .unknown: Text("sync.connection.unknown").foregroundStyle(.secondary)
                }
            }
            LabeledContent("sync.lastSuccess") {
                Text(snap.meta.lastSuccessAt.map(Formatting.dateTime) ?? model.tr("common.never"))
            }
            LabeledContent("sync.totalCount") { Text(Formatting.number(snap.totalSynced)) }
            LabeledContent("sync.supportedTypes") {
                Text(model.tr("sync.supportedTypes.value", model.supportedTypes.count, model.catalog.importTypes.count))
            }
            LabeledContent("sync.state") { Text(stateText) }
        }
    }

    private var stateText: String {
        if model.isRunning { return model.tr("sync.state.running") }
        if model.failedTypeCount > 0 || model.snapshot.lastOutcome == .offline { return model.tr("sync.state.error") }
        if model.snapshot.queue.batchCount > 0 { return model.tr("sync.state.waiting") }
        return model.tr("sync.state.idle")
    }

    private var importSection: some View {
        Section("sync.section.import") {
            let total = model.supportedTypes.count
            let done = model.completedTypeCount
            LabeledContent("sync.import.types") {
                Text(model.tr("sync.import.value", done, total))
            }
            if total > 0 { ProgressView(value: Double(done), total: Double(total)) }
            if model.isRunning, let name = model.currentTypeName {
                LabeledContent("sync.import.current") { Text(name) }
            }
        }
    }

    private var queueSection: some View {
        let snap = model.snapshot
        return Section("sync.section.queue") {
            LabeledContent("sync.queue.pending") {
                Text(model.tr("sync.queue.value", snap.queue.batchCount, Formatting.bytes(snap.queue.bytes)))
            }
            LabeledContent("sync.queue.failed") { Text(Formatting.number(model.failedTypeCount)) }
            LabeledContent("sync.queue.lastError") {
                Text(snap.meta.lastErrorAt.map(Formatting.dateTime) ?? model.tr("common.none"))
            }
            if let message = snap.meta.lastError, model.failedTypeCount > 0 || snap.lastOutcome == .offline {
                Text(message).font(.caption.monospaced()).foregroundStyle(.secondary)
            }
        }
    }

    private var actionsSection: some View {
        Section {
            Button {
                Task { await model.sync(.manual) }
            } label: {
                HStack {
                    Text("sync.now")
                    if model.isRunning { Spacer(); ProgressView() }
                }
            }
            .disabled(model.isRunning)
            if model.failedTypeCount > 0 || model.snapshot.queue.batchCount > 0 || model.snapshot.lastOutcome == .offline {
                Button("sync.retry") { Task { await model.sync(.manual) } }
                    .disabled(model.isRunning)
            }
        }
    }

    private var typesSection: some View {
        Section("sync.section.types") {
            ForEach(model.catalog.groups.filter { group in model.supportedTypes.contains { $0.group == group } }, id: \.self) { group in
                let types = model.supportedTypes.filter { $0.group == group }
                DisclosureGroup {
                    ForEach(types) { type in
                        TypeRow(item: type)
                    }
                } label: {
                    HStack {
                        Text(model.groupName(group))
                        Spacer()
                        Text(model.tr("sync.group.value", types.filter { model.status(of: $0) == .complete }.count, types.count))
                            .font(.caption).foregroundStyle(.secondary)
                    }
                }
            }
        }
    }
}

private struct TypeRow: View {
    @Environment(AppModel.self) private var model
    let item: CatalogType

    var body: some View {
        let state = model.snapshot.states[item.id]
        VStack(alignment: .leading, spacing: 2) {
            HStack {
                Text(model.typeName(item))
                Spacer()
                statusLabel
            }
            if let count = state?.syncedCount, count > 0 {
                Text(model.tr("sync.item.count", Formatting.number(count)))
                    .font(.caption).foregroundStyle(.secondary)
            }
            if let error = state?.lastError, let at = state?.lastErrorAt {
                Text("\(Formatting.dateTime(at)) · \(error)")
                    .font(.caption2.monospaced()).foregroundStyle(.red)
            }
        }
    }

    @ViewBuilder private var statusLabel: some View {
        switch model.status(of: item) {
        case .running: Label("status.running", systemImage: "arrow.triangle.2.circlepath").foregroundStyle(.blue)
        case .waiting: Label("status.waiting", systemImage: "clock").foregroundStyle(.orange)
        case .complete: Label("status.complete", systemImage: "checkmark.circle").foregroundStyle(.green)
        case .failed: Label("status.failed", systemImage: "exclamationmark.triangle").foregroundStyle(.red)
        case .notStarted: Label("status.notStarted", systemImage: "circle.dashed").foregroundStyle(.secondary)
        }
    }
}
