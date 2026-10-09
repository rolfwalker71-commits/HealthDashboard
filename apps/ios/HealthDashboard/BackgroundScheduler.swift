import BackgroundTasks
import Foundation
import HealthSyncKit

/// Hintergrundaufgaben. iOS entscheidet, ob und wann sie laufen; es gibt keine festen Intervalle.
nonisolated enum BackgroundScheduler {
    static let refreshID = "com.rolfwalker.HealthSync.refresh"
    static let processingID = "com.rolfwalker.HealthSync.processing"

    private struct TaskBox: @unchecked Sendable {
        let task: BGTask
    }

    static func register() {
        for id in [refreshID, processingID] {
            BGTaskScheduler.shared.register(forTaskWithIdentifier: id, using: nil) { task in
                handle(TaskBox(task: task))
            }
        }
    }

    private static func handle(_ box: TaskBox) {
        let work = Task { @MainActor in
            scheduleAll()
            let outcome = await AppModel.shared.syncInBackground()
            box.task.setTaskCompleted(success: outcome == .completed)
        }
        box.task.expirationHandler = { work.cancel() }
    }

    @MainActor static func scheduleAll() {
        guard AppModel.shared.isSignedIn, AppModel.shared.autoSync else { return }
        let refresh = BGAppRefreshTaskRequest(identifier: refreshID)
        refresh.earliestBeginDate = Date(timeIntervalSinceNow: 15 * 60)
        let processing = BGProcessingTaskRequest(identifier: processingID)
        processing.requiresNetworkConnectivity = true
        processing.requiresExternalPower = false
        processing.earliestBeginDate = Date(timeIntervalSinceNow: 60 * 60)
        // Fehler (z. B. im Simulator) sind erwartbar und unkritisch.
        try? BGTaskScheduler.shared.submit(refresh)
        try? BGTaskScheduler.shared.submit(processing)
    }
}
