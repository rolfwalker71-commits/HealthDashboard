import { defaultStat, displayValue, formatValue, pointValue } from "./catalog";
import type { CatalogType, SeriesPoint } from "./types";

const t = (over: Partial<CatalogType>): CatalogType => ({
  id: "x", kind: "quantity", group: "other", unit: "count", aggregation: "avg", sync: "sync", sensitive: false,
  name: { de: "X", en: "X" }, ...over,
});

describe("Wertanzeige", () => {
  it("rechnet Anteile in Prozent um", () => {
    expect(displayValue(t({ unit: "percent" }), "x", 0.953)).toEqual({ value: 95.3, unit: "%" });
    expect(formatValue(t({ unit: "percent" }), "x", 0.2)).toBe("20 %");
  });
  it("zeigt grosse Distanzen in Kilometern", () => {
    const id = "HKQuantityTypeIdentifierDistanceWalkingRunning";
    expect(formatValue(t({ id, unit: "m" }), id, 12345)).toBe("12.3 km");
    expect(formatValue(t({ id, unit: "m" }), id, 800)).toBe("800 m");
  });
  it("zeigt Körpergrösse in cm", () => {
    const id = "HKQuantityTypeIdentifierHeight";
    expect(formatValue(t({ id, unit: "m" }), id, 1.82)).toBe("182 cm");
  });
  it("markiert fehlende Werte statt 0 anzuzeigen", () => {
    expect(formatValue(t({}), "x", null)).toBe("–");
    expect(formatValue(t({}), "x", undefined)).toBe("–");
  });
  it("wählt Standardstatistik nach Aggregationsart", () => {
    expect(defaultStat(t({ aggregation: "sum" }))).toBe("sum");
    expect(defaultStat(t({ aggregation: "avg" }))).toBe("avg");
    expect(defaultStat(undefined)).toBe("avg");
  });
  it("liest Statistik aus Zeitreihenpunkten", () => {
    const p: SeriesPoint = { bucket: "2026-01-01", count: 2, days: 1, sum: 10, min: 1, max: 9, avg: 5, duration_s: null };
    expect([pointValue(p, "sum"), pointValue(p, "min"), pointValue(p, "max"), pointValue(p, "avg")]).toEqual([10, 1, 9, 5]);
  });
});
