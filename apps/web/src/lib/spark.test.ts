import { describe, expect, it } from "vitest";
import {
  BASELINE_DAYS, daysBetween, denseSeries, deltaTone, fetchWindow, goodDirection, nearestIndex, rankUnusual, sparkStats, toneOfType, typeKey,
} from "./spark";
import type { CatalogType, SeriesPoint } from "./types";

const pt = (bucket: string, avg: number | null, sum: number | null = null): SeriesPoint =>
  ({ bucket, count: 1, days: 1, sum, min: avg, max: avg, avg, duration_s: null });
const spec = (aggregation: CatalogType["aggregation"]): CatalogType =>
  ({ id: "x", kind: "quantity", group: "heart", unit: null, aggregation, sync: "sync", sensitive: false, name: { de: "X", en: "X" } });

describe("Verlaufs-Logik", () => {
  it("daysBetween liefert alle Tage inklusive Grenzen", () => {
    expect(daysBetween("2026-10-08", "2026-10-10")).toEqual(["2026-10-08", "2026-10-09", "2026-10-10"]);
    expect(daysBetween("2026-02-27", "2026-03-01")).toHaveLength(3); // kein Schaltjahr
  });

  it("fetchWindow holt mindestens Basis plus einen Tag, zeigt aber nur den gewählten Zeitraum", () => {
    const w = fetchWindow("7d", new Date("2026-10-10T12:00:00"));
    expect(w.show).toBe(7);
    expect(daysBetween(w.from, w.to)).toHaveLength(BASELINE_DAYS + 1);
    expect(fetchWindow("1y", new Date("2026-10-10T12:00:00")).show).toBe(365);
  });

  it("denseSeries füllt fehlende Tage mit null und wählt den Wert nach Aggregation", () => {
    const days = ["2026-10-08", "2026-10-09", "2026-10-10"];
    expect(denseSeries([pt("2026-10-08", 60, 600), pt("2026-10-10", 62, 620)], spec("avg"), days)).toEqual([60, null, 62]);
    expect(denseSeries([pt("2026-10-08", 60, 600)], spec("sum"), days)).toEqual([600, null, null]);
  });

  it("sparkStats: Abweichung und üblicher Bereich gegenüber den 28 Tagen davor", () => {
    const base = Array.from({ length: 28 }, (_, i) => 50 + (i % 4)); // 50..53
    const s = sparkStats([...base, 70]);
    expect(s.last).toBe(70);
    expect(s.lastIdx).toBe(28);
    expect(s.pct).toBeCloseTo(((70 - 51.5) / 51.5) * 100, 5);
    expect(s.band![0]).toBeLessThan(s.band![1]);
    expect(s.z).toBeGreaterThan(5);
  });

  it("sparkStats: unvollständiger letzter Tag (heute) ergibt keine Abweichung", () => {
    const base = Array.from({ length: 28 }, () => 8000);
    const s = sparkStats([...base, 1500], true);
    expect(s.partial).toBe(true);
    expect(s.pct).toBeNull();
    expect(s.z).toBeNull();
    expect(s.last).toBe(1500);
  });

  it("sparkStats: zu wenig Verlauf ergibt keine Abweichung, leere Reihe keinen Wert", () => {
    expect(sparkStats([60, 61, 62]).pct).toBeNull();
    const none = sparkStats([null, null]);
    expect(none.last).toBeNull();
    expect(none.lastIdx).toBe(-1);
  });

  it("sparkStats: letzter vorhandener Wert zählt, wenn der Tag davor leer ist", () => {
    const v: (number | null)[] = [...Array.from({ length: 20 }, () => 97), 98, null, null];
    expect(sparkStats(v).lastIdx).toBe(20);
    expect(sparkStats(v).last).toBe(98);
  });

  it("nearestIndex springt über Lücken", () => {
    expect(nearestIndex([1, null, null, 4], 1)).toBe(0);
    expect(nearestIndex([1, null, null, 4], 2)).toBe(3);
    expect(nearestIndex([null, null], 0)).toBe(-1);
  });

  it("rankUnusual sortiert nach |z| und ignoriert Kleines", () => {
    const st = (z: number | null) => ({ ...sparkStats([]), z, pct: z === null ? null : z * 10 });
    const r = rankUnusual([{ type: "a", stats: st(0.4) }, { type: "b", stats: st(-3) }, { type: "c", stats: st(2) }, { type: "d", stats: st(null) }]);
    expect(r.map((x) => x.type)).toEqual(["b", "c"]);
    expect(rankUnusual([{ type: "a", stats: st(5) }, { type: "b", stats: st(4) }], 1).map((x) => x.type)).toEqual(["a"]);
  });

  it("Richtung nur dort, wo sie anerkannt ist; sonst wertfrei", () => {
    expect(goodDirection("HKQuantityTypeIdentifierRestingHeartRate")).toBe(-1);
    expect(goodDirection("HKQuantityTypeIdentifierHeartRateVariabilitySDNN")).toBe(1);
    expect(goodDirection("HKQuantityTypeIdentifierBodyMass")).toBe(0);
    expect(deltaTone(-9, -1)).toBe("good");
    expect(deltaTone(-9, 1)).toBe("bad");
    expect(deltaTone(-9, 0)).toBe("neutral");
    expect(deltaTone(0.2, 1)).toBe("neutral");
  });

  it("Kürzel und Farbton", () => {
    expect(typeKey("HKQuantityTypeIdentifierStepCount")).toBe("StepCount");
    expect(typeKey("HKCategoryTypeIdentifierSleepAnalysis")).toBe("SleepAnalysis");
    expect(toneOfType("HKQuantityTypeIdentifierHeartRateVariabilitySDNN", "heart")).toBe("hrv");
    expect(toneOfType("HKQuantityTypeIdentifierHeartRate", "heart")).toBe("heart");
  });
});
