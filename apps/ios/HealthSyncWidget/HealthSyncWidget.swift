import HealthSyncKit
import SwiftUI
import WidgetKit

// MARK: Timeline

struct SyncEntry: TimelineEntry {
    let date: Date
    /// nil: die App hat noch nie einen Status geschrieben (nicht eingerichtet).
    let status: WidgetStatus?
}

struct SyncProvider: TimelineProvider {
    /// Höchstens alle 30 Minuten neu laden; nach jedem Sync stösst die App zusätzlich einen Reload an.
    static let refreshInterval: TimeInterval = 30 * 60

    func placeholder(in context: Context) -> SyncEntry { SyncEntry(date: Date(), status: Self.sample) }

    func getSnapshot(in context: Context, completion: @escaping (SyncEntry) -> Void) {
        completion(SyncEntry(date: Date(), status: context.isPreview ? Self.sample : WidgetStatus.load()))
    }

    func getTimeline(in context: Context, completion: @escaping (Timeline<SyncEntry>) -> Void) {
        let now = Date()
        let entry = SyncEntry(date: now, status: WidgetStatus.load())
        completion(Timeline(entries: [entry], policy: .after(now.addingTimeInterval(Self.refreshInterval))))
    }

    static var sample: WidgetStatus {
        WidgetStatus(
            lastSuccessAt: Date().addingTimeInterval(-25 * 60), syncedCount: 1_284_503, state: .ok,
            historyPercent: 73
        )
    }
}

// MARK: Gestaltung

private enum Palette {
    // Passend zum App-Icon (AppIcon.icon): Korall nach Karmin, dunkel abgestuft.
    static let coral = Color(red: 1.0, green: 0.353, blue: 0.431)
    static let crimson = Color(red: 0.698, green: 0.071, blue: 0.271)
    static let backgroundTop = Color(red: 0.60, green: 0.122, blue: 0.251)
    static let backgroundBottom = Color(red: 0.251, green: 0.035, blue: 0.122)
    static let ok = Color(red: 0.55, green: 0.95, blue: 0.70)
    static let warning = Color(red: 1.0, green: 0.80, blue: 0.40)
}

private struct SyncBackground: View {
    var body: some View {
        ZStack {
            LinearGradient(colors: [Palette.backgroundTop, Palette.backgroundBottom], startPoint: .topLeading, endPoint: .bottomTrailing)
            RadialGradient(colors: [Palette.coral.opacity(0.35), .clear], center: .topLeading, startRadius: 0, endRadius: 180)
        }
    }
}

private struct StateInfo {
    let text: LocalizedStringResource
    let symbol: String
    let color: Color

    init(_ status: WidgetStatus?, now: Date) {
        guard let status else {
            text = "widget.state.setup"; symbol = "gearshape"; color = Palette.warning
            return
        }
        if status.state == .error {
            text = "widget.state.error"; symbol = "exclamationmark.triangle.fill"; color = Palette.warning
        } else if status.isStale(now: now) {
            text = "widget.state.stale"; symbol = "clock.badge.exclamationmark.fill"; color = Palette.warning
        } else if status.state == .pending {
            text = "widget.state.pending"; symbol = "clock.fill"; color = Palette.warning
        } else {
            text = "widget.state.ok"; symbol = "checkmark.circle.fill"; color = Palette.ok
        }
    }
}

private struct StateBadge: View {
    let info: StateInfo

    var body: some View {
        Label {
            Text(info.text).font(.caption.weight(.semibold))
        } icon: {
            Image(systemName: info.symbol)
        }
        .foregroundStyle(info.color)
        .lineLimit(1)
        .minimumScaleFactor(0.8)
    }
}

private struct BigNumber: View {
    let status: WidgetStatus?
    let size: CGFloat

    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            Text(status.map { Formatting.number($0.syncedCount) } ?? "–")
                .font(.system(size: size, weight: .heavy, design: .rounded))
                .foregroundStyle(.white)
                .lineLimit(1)
                .minimumScaleFactor(0.4)
                .contentTransition(.numericText())
            Text("widget.values")
                .font(.caption.weight(.medium))
                .foregroundStyle(.white.opacity(0.75))
        }
    }
}

private struct LastSyncText: View {
    let status: WidgetStatus?

    var body: some View {
        VStack(alignment: .leading, spacing: 1) {
            Text("widget.lastSync").font(.caption2).foregroundStyle(.white.opacity(0.7))
            Text(status?.lastSuccessAt.map(Formatting.dateTime) ?? String(localized: "widget.never"))
                .font(.caption.weight(.semibold).monospacedDigit())
                .foregroundStyle(.white)
                .lineLimit(1)
                .minimumScaleFactor(0.8)
        }
    }
}

private struct HistoryBar: View {
    let percent: Int

    var body: some View {
        VStack(alignment: .leading, spacing: 4) {
            HStack {
                Text("widget.history").font(.caption2).foregroundStyle(.white.opacity(0.7))
                Spacer()
                Text("\(percent) %").font(.system(.caption, design: .rounded, weight: .heavy)).foregroundStyle(.white)
            }
            ProgressView(value: Double(percent), total: 100)
                .progressViewStyle(.linear)
                .tint(Palette.coral)
        }
    }
}

// MARK: Ansichten

struct SyncWidgetView: View {
    @Environment(\.widgetFamily) private var family
    let entry: SyncEntry

    var body: some View {
        Group {
            switch family {
            case .systemMedium: medium
            default: small
            }
        }
        .containerBackground(for: .widget) { SyncBackground() }
    }

    private var info: StateInfo { StateInfo(entry.status, now: entry.date) }

    private var small: some View {
        VStack(alignment: .leading, spacing: 6) {
            StateBadge(info: info)
            Spacer(minLength: 0)
            BigNumber(status: entry.status, size: 34)
            LastSyncText(status: entry.status)
        }
        .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .leading)
    }

    private var medium: some View {
        HStack(alignment: .center, spacing: 16) {
            VStack(alignment: .leading, spacing: 8) {
                StateBadge(info: info)
                Spacer(minLength: 0)
                BigNumber(status: entry.status, size: 44)
            }
            VStack(alignment: .leading, spacing: 12) {
                Spacer(minLength: 0)
                LastSyncText(status: entry.status)
                HistoryBar(percent: entry.status?.historyPercent ?? 0)
                Spacer(minLength: 0)
            }
            .frame(maxWidth: .infinity, alignment: .leading)
        }
        .frame(maxWidth: .infinity, maxHeight: .infinity)
    }
}

struct HealthSyncWidget: Widget {
    let kind = "HealthSyncWidget"

    var body: some WidgetConfiguration {
        StaticConfiguration(kind: kind, provider: SyncProvider()) { entry in
            SyncWidgetView(entry: entry)
        }
        .configurationDisplayName("widget.name")
        .description("widget.description")
        .supportedFamilies([.systemSmall, .systemMedium])
    }
}

#Preview("Klein", as: .systemSmall) {
    HealthSyncWidget()
} timeline: {
    SyncEntry(date: .now, status: SyncProvider.sample)
    SyncEntry(date: .now, status: WidgetStatus(lastSuccessAt: .now.addingTimeInterval(-60 * 3600), syncedCount: 52_310, state: .ok, historyPercent: 100))
    SyncEntry(date: .now, status: nil)
}

#Preview("Mittel", as: .systemMedium) {
    HealthSyncWidget()
} timeline: {
    SyncEntry(date: .now, status: SyncProvider.sample)
    SyncEntry(date: .now, status: WidgetStatus(lastSuccessAt: .now.addingTimeInterval(-3600), syncedCount: 980, state: .error, historyPercent: 12))
}
