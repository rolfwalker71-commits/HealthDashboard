import HealthSyncKit
import SwiftUI

/// Einrichtung in drei Schritten: Server, Anmeldung, Zugriff auf Health. Danach wechselt RootView
/// von selbst zur Synchronisation (sobald angemeldet und der Health-Zugriff angefragt wurde).
struct OnboardingView: View {
    @Environment(AppModel.self) private var model
    @State private var url = ""
    @State private var email = ""
    @State private var password = ""
    @State private var testResult: ConnectionTestResult?
    @State private var serverConfirmed = false
    @State private var errorText: String?
    @State private var busy = false

    private let totalSteps = 3

    /// Schritt 1 Server, 2 Anmeldung, 3 Health. Wer schon angemeldet ist, startet bei 3.
    private var step: Int {
        if model.isSignedIn { return 3 }
        return serverConfirmed ? 2 : 1
    }

    var body: some View {
        VStack(spacing: 0) {
            header
            ScrollView {
                VStack(alignment: .leading, spacing: 16) {
                    switch step {
                    case 1: serverStep
                    case 2: loginStep
                    default: healthStep
                    }
                }
                .padding(20)
                .frame(maxWidth: 520, alignment: .leading)
                .frame(maxWidth: .infinity)
            }
            .scrollDismissesKeyboard(.interactively)
        }
        .onAppear { if url.isEmpty { url = model.serverURLString } }
        .animation(.easeInOut(duration: 0.2), value: step)
    }

    // MARK: Kopf mit Fortschritt

    private var header: some View {
        VStack(alignment: .leading, spacing: 10) {
            HStack(spacing: 6) {
                ForEach(1...totalSteps, id: \.self) { index in
                    Capsule()
                        .fill(index <= step ? Color.accentColor : Color.secondary.opacity(0.25))
                        .frame(height: 6)
                }
            }
            .accessibilityHidden(true)
            Text(model.tr("onboarding.step", step, totalSteps))
                .font(.footnote.weight(.semibold))
                .foregroundStyle(.secondary)
            Text(model.tr("onboarding.step\(step).title"))
                .font(.largeTitle.bold())
        }
        .padding(.horizontal, 20)
        .padding(.top, 24)
        .frame(maxWidth: 520, alignment: .leading)
        .frame(maxWidth: .infinity)
    }

    // MARK: Schritt 1: Server

    @ViewBuilder private var serverStep: some View {
        Text("onboarding.step1.text").foregroundStyle(.secondary)
        TextField("login.server.placeholder", text: $url)
            .keyboardType(.URL)
            .textContentType(.URL)
            .textInputAutocapitalization(.never)
            .autocorrectionDisabled()
            .padding(12)
            .background(.fill.tertiary, in: RoundedRectangle(cornerRadius: 10))
            .onChange(of: url) { _, _ in testResult = nil }
        switch testResult {
        case .ok:
            Label("login.test.ok", systemImage: "checkmark.circle").foregroundStyle(.green)
        case .failed(let text):
            Label(text, systemImage: "exclamationmark.triangle").foregroundStyle(.red)
        case nil:
            EmptyView()
        }
        if testResult == .ok {
            primaryButton("onboarding.next") { serverConfirmed = true }
        } else {
            primaryButton("login.test", disabled: url.trimmingCharacters(in: .whitespaces).isEmpty) {
                Task { await test() }
            }
        }
    }

    // MARK: Schritt 2: Anmelden

    @ViewBuilder private var loginStep: some View {
        Text("onboarding.step2.text").foregroundStyle(.secondary)
        Text(url).font(.footnote.monospaced()).foregroundStyle(.secondary).lineLimit(1)
        TextField("login.email", text: $email)
            .keyboardType(.emailAddress)
            .textContentType(.username)
            .textInputAutocapitalization(.never)
            .autocorrectionDisabled()
            .padding(12)
            .background(.fill.tertiary, in: RoundedRectangle(cornerRadius: 10))
        SecureField("login.password", text: $password)
            .textContentType(.password)
            .padding(12)
            .background(.fill.tertiary, in: RoundedRectangle(cornerRadius: 10))
        if let errorText {
            Label(errorText, systemImage: "exclamationmark.triangle").foregroundStyle(.red)
        }
        primaryButton("login.button", disabled: email.isEmpty || password.isEmpty) {
            Task { await signIn() }
        }
        Button("onboarding.back") {
            errorText = nil
            serverConfirmed = false
        }
        .disabled(busy)
    }

    // MARK: Schritt 3: Health

    @ViewBuilder private var healthStep: some View {
        if let email = model.credentials?.email {
            Label(model.tr("onboarding.signedInAs", email), systemImage: "person.crop.circle.badge.checkmark")
                .font(.footnote).foregroundStyle(.secondary)
        }
        Image(systemName: "heart.text.square.fill")
            .font(.system(size: 56))
            .foregroundStyle(Color.accentColor)
            .accessibilityHidden(true)
        Text("onboarding.step3.text")
        Label("onboarding.step3.readOnly", systemImage: "lock.shield")
            .font(.callout).foregroundStyle(.secondary)
        if !model.healthDataAvailable {
            Label("onboarding.step3.unavailable", systemImage: "exclamationmark.triangle").foregroundStyle(.orange)
        }
        primaryButton("onboarding.finish", disabled: !model.healthDataAvailable) {
            Task { await allowHealth() }
        }
    }

    // MARK: Bausteine und Aktionen

    private func primaryButton(_ title: LocalizedStringKey, disabled: Bool = false, action: @escaping () -> Void) -> some View {
        Button(action: action) {
            HStack {
                Text(title).fontWeight(.semibold)
                if busy { ProgressView() }
            }
            .frame(maxWidth: .infinity, minHeight: 28)
        }
        .buttonStyle(.borderedProminent)
        .controlSize(.large)
        .disabled(disabled || busy)
    }

    private func test() async {
        busy = true
        testResult = await model.connectionTest(urlText: url)
        busy = false
    }

    private func signIn() async {
        busy = true
        errorText = await model.login(urlText: url, email: email, password: password)
        if errorText == nil { password = "" }
        busy = false
    }

    private func allowHealth() async {
        busy = true
        await model.requestHealthAuthorization()
        busy = false
    }
}
