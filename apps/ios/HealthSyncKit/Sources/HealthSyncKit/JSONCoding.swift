import Foundation

/// JSON-Konfiguration für Server und lokale Dateien: ISO 8601 in UTC.
public enum JSONCoding {
    public static func encoder() -> JSONEncoder {
        let encoder = JSONEncoder()
        encoder.dateEncodingStrategy = .custom { date, enc in
            var container = enc.singleValueContainer()
            try container.encode(Self.string(from: date))
        }
        return encoder
    }

    public static func decoder() -> JSONDecoder {
        let decoder = JSONDecoder()
        decoder.dateDecodingStrategy = .custom { dec in
            let text = try dec.singleValueContainer().decode(String.self)
            guard let date = Self.date(from: text) else {
                throw DecodingError.dataCorrupted(
                    .init(codingPath: dec.codingPath, debugDescription: "Ungültiges Datum")
                )
            }
            return date
        }
        return decoder
    }

    public static func string(from date: Date) -> String {
        date.formatted(Date.ISO8601FormatStyle(includingFractionalSeconds: true))
    }

    /// Akzeptiert mit/ohne Sekundenbruchteile und ohne Zeitzone (dann UTC).
    public static func date(from text: String) -> Date? {
        let fractional = Date.ISO8601FormatStyle(includingFractionalSeconds: true)
        let plain = Date.ISO8601FormatStyle()
        if let d = try? Date(text, strategy: fractional) { return d }
        if let d = try? Date(text, strategy: plain) { return d }
        let hasZone = text.hasSuffix("Z") || text.range(of: #"[+-]\d{2}:?\d{2}$"#, options: .regularExpression) != nil
        if !hasZone { return date(from: text + "Z") }
        return nil
    }
}
