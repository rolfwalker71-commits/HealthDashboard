import SwiftUI

struct RootView: View {
    @Environment(AppModel.self) private var model

    var body: some View {
        if model.needsOnboarding {
            OnboardingView()
        } else if model.isSignedIn, !model.requestStateResolved, model.healthDataAvailable {
            // Kurz warten, bis feststeht, ob der Health-Zugriff schon angefragt wurde (vermeidet Flackern).
            ProgressView()
        } else if model.isSignedIn {
            TabView {
                SyncView()
                    .tabItem { Label("tab.sync", systemImage: "arrow.triangle.2.circlepath") }
                PermissionsView()
                    .tabItem { Label("tab.permissions", systemImage: "heart.text.square") }
                DevicesView()
                    .tabItem { Label("tab.devices", systemImage: "iphone.gen3") }
                SettingsView()
                    .tabItem { Label("tab.settings", systemImage: "gearshape") }
            }
        }
    }
}
