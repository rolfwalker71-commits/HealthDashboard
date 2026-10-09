import { formatDate, formatDateTime, formatDay, formatDuration, formatNumber, formatTime, isoDay } from "./format";

describe("Formatierung (Schweiz)", () => {
  it("formatiert Datum und Zeit als dd.MM.yyyy HH:mm in der Benutzerzeitzone", () => {
    const d = "2026-10-09T16:30:00Z"; // Sommerzeit: UTC+2
    expect(formatDateTime(d, "Europe/Zurich")).toBe("09.10.2026 18:30");
    expect(formatDate(d, "Europe/Zurich")).toBe("09.10.2026");
    expect(formatTime(d, "Europe/Zurich")).toBe("18:30");
    expect(formatDateTime(d, "UTC")).toBe("09.10.2026 16:30");
  });
  it("verwendet 24-Stunden-Anzeige, Mitternacht als 00:00", () => {
    expect(formatTime("2026-01-01T23:00:00Z", "Europe/Zurich")).toBe("00:00");
  });
  it("berücksichtigt Winterzeit", () => {
    expect(formatDateTime("2026-01-15T12:00:00Z", "Europe/Zurich")).toBe("15.01.2026 13:00");
  });
  it("wandelt Kalendertage um", () => {
    expect(formatDay("2026-03-02")).toBe("02.03.2026");
    expect(isoDay(new Date(2026, 2, 2))).toBe("2026-03-02");
  });
  it("formatiert Zahlen nach Schweizer Konvention", () => {
    expect(formatNumber(1234567.891, 1)).toBe("1’234’567.9");
    expect(formatNumber(0.5, 2)).toBe("0.5");
    expect(formatNumber(1000, 0)).toBe("1\u2019000");
    expect(formatNumber(-1234.56, 1)).toBe("-1\u2019234.6");
    expect(formatNumber(12, 2)).toBe("12");
    expect(formatNumber(-0.001, 1)).toBe("0");
  });
  it("formatiert Dauern", () => {
    expect(formatDuration(45 * 60)).toBe("45 min");
    expect(formatDuration(7.5 * 3600)).toBe("7 h 30 min");
  });
});
