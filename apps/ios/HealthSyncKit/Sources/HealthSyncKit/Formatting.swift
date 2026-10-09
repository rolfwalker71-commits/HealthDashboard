import Foundation

/// Anzeigeformate der UI: `dd.MM.yyyy HH:mm` (24 h) und Schweizer Zahlen.
public enum Formatting {
    public static let swissLocale = Locale(identifier: "de_CH")

    public static func dateTime(_ date: Date) -> String { dateTime(date, timeZone: .current) }

    public static func dateTime(_ date: Date, timeZone: TimeZone) -> String {
        format(date, "dd.MM.yyyy HH:mm", timeZone)
    }

    public static func day(_ date: Date) -> String { day(date, timeZone: .current) }

    public static func day(_ date: Date, timeZone: TimeZone) -> String {
        format(date, "dd.MM.yyyy", timeZone)
    }

    private static func format(_ date: Date, _ pattern: String, _ timeZone: TimeZone) -> String {
        let f = DateFormatter()
        f.locale = Locale(identifier: "en_US_POSIX")
        f.calendar = Calendar(identifier: .gregorian)
        f.timeZone = timeZone
        f.dateFormat = pattern
        return f.string(from: date)
    }

    /// Zahl nach Schweizer Konvention (z. B. 1’234’567).
    public static func number(_ value: Int) -> String {
        let f = NumberFormatter()
        f.locale = swissLocale
        f.numberStyle = .decimal
        return f.string(from: NSNumber(value: value)) ?? String(value)
    }

    /// Dateigrösse mit Schweizer Dezimalzeichen (z. B. 1,5 MB).
    public static func bytes(_ value: Int64) -> String {
        let units = ["B", "KB", "MB", "GB"]
        var size = Double(value)
        var index = 0
        while size >= 1000, index < units.count - 1 {
            size /= 1000
            index += 1
        }
        let f = NumberFormatter()
        f.locale = swissLocale
        f.numberStyle = .decimal
        f.maximumFractionDigits = index == 0 ? 0 : 1
        return "\(f.string(from: NSNumber(value: size)) ?? "\(size)") \(units[index])"
    }
}
