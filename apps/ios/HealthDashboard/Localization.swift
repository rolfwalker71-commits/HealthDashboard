import Foundation
import HealthSyncKit

enum AppLanguage: String, CaseIterable, Identifiable {
    case system, de, en
    var id: String { rawValue }
}

extension AppModel {
    /// Tatsächlich verwendete Sprache ("de" oder "en").
    var effectiveLanguage: String {
        switch language {
        case .de: "de"
        case .en: "en"
        case .system: Bundle.main.preferredLocalizations.first == "de" ? "de" : "en"
        }
    }

    var locale: Locale {
        effectiveLanguage == "de" ? Locale(identifier: "de_CH") : Locale(identifier: "en_CH")
    }

    /// Übersetzt einen Schlüssel der String Catalog in der gewählten Sprache (für zusammengesetzte Texte).
    func tr(_ key: String, _ args: CVarArg...) -> String {
        let bundle = Bundle.main.path(forResource: effectiveLanguage, ofType: "lproj").flatMap(Bundle.init(path:)) ?? .main
        let format = bundle.localizedString(forKey: key, value: key, table: nil)
        return args.isEmpty ? format : String(format: format, locale: Formatting.swissLocale, arguments: args)
    }
}
