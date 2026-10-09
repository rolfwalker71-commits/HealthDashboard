import { dailySeries, filenameFrom, formatChange, formatHours, validateCustomRange } from "./reports";

describe("Berichte: Hilfen", () => {
  it("prüft freie Zeiträume wie der Server", () => {
    const today = "2026-10-09";
    expect(validateCustomRange("", "2026-10-01", today)).toBe("missing");
    expect(validateCustomRange("2026-10-05", "2026-10-01", today)).toBe("order");
    expect(validateCustomRange("2026-10-01", "2026-10-10", today)).toBe("future");
    expect(validateCustomRange("2025-01-01", "2026-10-09", today)).toBe("tooLong");
    expect(validateCustomRange("2025-09-05", "2026-10-09", today)).toBe(null); // genau 400 Tage
    expect(validateCustomRange("2025-09-04", "2026-10-09", today)).toBe("tooLong"); // 401 Tage
    expect(validateCustomRange("2026-10-09", "2026-10-09", today)).toBe(null);
  });

  it("formatiert Veränderungen mit Vorzeichen im Schweizer Format", () => {
    expect(formatChange(25)).toBe("+25 %");
    expect(formatChange(-3.25)).toBe("-3.3 %".replace("3.3", "3.3"));
    expect(formatChange(1234.5)).toBe("+1’234.5 %");
    expect(formatChange(0)).toBe("±0 %");
    expect(formatChange(null)).toBe("–");
  });

  it("formatiert Stunden", () => {
    expect(formatHours(7.1666)).toBe("7 h 10 min");
    expect(formatHours(8)).toBe("8 h 00 min");
    expect(formatHours(null)).toBe("–");
  });

  it("lässt Tage ohne Messung als Lücke (null), nie als 0", () => {
    const s = dailySeries([["2026-09-28", 1000], ["2026-09-30", 3000]], "2026-09-28", "2026-10-01");
    expect(s).toEqual([["2026-09-28", 1000], ["2026-09-29", null], ["2026-09-30", 3000], ["2026-10-01", null]]);
  });

  it("liest den Dateinamen aus dem Download-Header", () => {
    expect(filenameFrom('attachment; filename="bericht-2026-09-28_2026-10-04.pdf"', "x")).toBe("bericht-2026-09-28_2026-10-04.pdf");
    expect(filenameFrom(null, "bericht.pdf")).toBe("bericht.pdf");
  });
});
