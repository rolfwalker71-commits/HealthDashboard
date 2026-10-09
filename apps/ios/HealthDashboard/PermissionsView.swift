import HealthSyncKit
import SwiftUI

struct PermissionsView: View {
    @Environment(AppModel.self) private var model
    @Environment(\.openURL) private var openURL

    var body: some View {
        NavigationStack {
            List {
                Section {
                    Text("perm.intro").font(.callout)
                    Text("perm.honest").font(.footnote).foregroundStyle(.secondary)
                }
                Section {
                    LabeledContent("perm.request.state") { Text(requestStateText) }
                    Button("perm.request") { Task { await model.requestHealthAuthorization() } }
                        .disabled(!model.healthDataAvailable)
                    Button("perm.openSettings") {
                        if let url = URL(string: UIApplication.openSettingsURLString) { openURL(url) }
                    }
                } footer: {
                    if !model.healthDataAvailable { Text("perm.unavailable") }
                }
                Section("perm.section.types") {
                    ForEach(model.catalog.groups, id: \.self) { group in
                        let types = model.catalog.types(inGroup: group)
                        DisclosureGroup {
                            ForEach(types) { PermissionRow(item: $0) }
                        } label: {
                            HStack {
                                Text(model.groupName(group))
                                Spacer()
                                Text("\(types.count)").font(.caption).foregroundStyle(.secondary)
                            }
                        }
                    }
                }
            }
            .navigationTitle("perm.title")
            .task { await model.refreshRequestState() }
        }
    }

    private var requestStateText: String {
        switch model.requestState {
        case .shouldRequest: model.tr("perm.state.open")
        case .requested: model.tr("perm.state.requested")
        case .unknown: model.tr("perm.state.unknown")
        }
    }
}

private struct PermissionRow: View {
    @Environment(AppModel.self) private var model
    let item: CatalogType

    var body: some View {
        VStack(alignment: .leading, spacing: 2) {
            HStack {
                Text(model.typeName(item))
                Spacer()
                label
            }
            if item.sensitive {
                Text("perm.sensitive").font(.caption2).foregroundStyle(.secondary)
            }
            if model.availability(of: item) == .supported, let n = model.snapshot.states[item.id]?.syncedCount, n > 0 {
                Text(model.tr("perm.dataFound", Formatting.number(n))).font(.caption).foregroundStyle(.secondary)
            }
        }
    }

    @ViewBuilder private var label: some View {
        switch model.availability(of: item) {
        case .supported: Text("perm.type.supported").font(.caption).foregroundStyle(.green)
        case .unavailableOnDevice: Text("perm.type.unavailable").font(.caption).foregroundStyle(.secondary)
        case .notSupported: Text("perm.type.unsupported").font(.caption).foregroundStyle(.secondary)
        case .staysLocal: Text("perm.type.local").font(.caption).foregroundStyle(.orange)
        }
    }
}
