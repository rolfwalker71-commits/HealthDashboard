import SwiftUI
import BackgroundTasks

@main
struct HealthSyncApp: App {
    @UIApplicationDelegateAdaptor(AppDelegate.self) private var delegate
    @Environment(\.scenePhase) private var scenePhase
    private let model = AppModel.shared

    var body: some Scene {
        WindowGroup {
            RootView()
                .environment(model)
                .environment(\.locale, model.locale)
        }
        .onChange(of: scenePhase) { _, phase in
            switch phase {
            case .active:
                Task { await model.didBecomeActive() }
            case .background:
                BackgroundScheduler.scheduleAll()
            default:
                break
            }
        }
    }
}

final class AppDelegate: NSObject, UIApplicationDelegate {
    func application(
        _ application: UIApplication,
        didFinishLaunchingWithOptions launchOptions: [UIApplication.LaunchOptionsKey: Any]? = nil
    ) -> Bool {
        // BGTask-Handler und Observer-Queries müssen bei jedem Start (auch im Hintergrund) bereitstehen.
        BackgroundScheduler.register()
        Task { @MainActor in AppModel.shared.bootstrap() }
        return true
    }
}
