import SwiftUI

struct LoginView: View {
    @Environment(AppModel.self) private var model
    @State private var url = ""
    @State private var email = ""
    @State private var password = ""
    @State private var testResult: ConnectionTestResult?
    @State private var errorText: String?
    @State private var busy = false

    var body: some View {
        NavigationStack {
            Form {
                Section {
                    Text("login.intro").font(.callout).foregroundStyle(.secondary)
                }
                Section("login.server") {
                    TextField("login.server.placeholder", text: $url)
                        .keyboardType(.URL)
                        .textContentType(.URL)
                        .textInputAutocapitalization(.never)
                        .autocorrectionDisabled()
                    Button("login.test") { Task { await test() } }
                        .disabled(url.isEmpty || busy)
                    switch testResult {
                    case .ok:
                        Label("login.test.ok", systemImage: "checkmark.circle").foregroundStyle(.green)
                    case .failed(let text):
                        Label(text, systemImage: "exclamationmark.triangle").foregroundStyle(.red)
                    case nil:
                        EmptyView()
                    }
                }
                Section("login.account") {
                    TextField("login.email", text: $email)
                        .keyboardType(.emailAddress)
                        .textContentType(.username)
                        .textInputAutocapitalization(.never)
                        .autocorrectionDisabled()
                    SecureField("login.password", text: $password)
                        .textContentType(.password)
                }
                if let errorText {
                    Section { Label(errorText, systemImage: "exclamationmark.triangle").foregroundStyle(.red) }
                }
                Section {
                    Button { Task { await signIn() } } label: {
                        HStack {
                            Text("login.button")
                            if busy { Spacer(); ProgressView() }
                        }
                    }
                    .disabled(url.isEmpty || email.isEmpty || password.isEmpty || busy)
                } footer: {
                    Text("login.footer")
                }
            }
            .navigationTitle("login.title")
            .onAppear { if url.isEmpty { url = model.serverURLString } }
        }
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
}
