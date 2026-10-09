import { changePct, outlierIndexes, previousPeriod, REFERENCE_BANDS } from "./insights";
import { templateWidgets } from "./templates";
import { toneColor, toneForPath } from "./colors";

describe("Vorperiode", () => {
  it("liegt direkt vor dem Zeitraum und ist gleich lang", () => {
    expect(previousPeriod("2026-10-01", "2026-10-30")).toEqual({ from: "2026-09-01", to: "2026-09-30", shiftDays: 30 });
    expect(previousPeriod("2026-10-03", "2026-10-09")).toEqual({ from: "2026-09-26", to: "2026-10-02", shiftDays: 7 });
  });
  it("kommt über Jahreswechsel und Schaltjahr zurecht", () => {
    expect(previousPeriod("2024-03-01", "2024-03-10")).toEqual({ from: "2024-02-20", to: "2024-02-29", shiftDays: 10 });
    expect(previousPeriod("2026-01-01", "2026-01-31").to).toBe("2025-12-31");
  });
});

describe("Veränderung in Prozent", () => {
  it("rechnet und meidet unsinnige Basen", () => {
    expect(changePct(110, 100)).toBeCloseTo(10);
    expect(changePct(90, 100)).toBeCloseTo(-10);
    expect(changePct(5, 0)).toBeNull();
    expect(changePct(null, 5)).toBeNull();
    expect(changePct(5, undefined)).toBeNull();
    expect(changePct(Infinity, 5)).toBeNull();
  });
});

describe("Ausreisser", () => {
  const base = Array.from({ length: 30 }, (_, i) => 50 + (i % 3));
  it("findet nur deutlich abweichende Werte und braucht genug Daten", () => {
    expect(outlierIndexes([...base, 90])).toEqual([30]);
    expect(outlierIndexes(base)).toEqual([]);
    expect(outlierIndexes([1, 2, 3, 100])).toEqual([]);
    expect(outlierIndexes(Array(30).fill(5))).toEqual([]);
  });
  it("überspringt Lücken", () => {
    expect(outlierIndexes([...base, null, 90])).toEqual([31]);
  });
});

describe("Richtwerte", () => {
  it("sind sinnvolle Bereiche", () => {
    for (const b of Object.values(REFERENCE_BANDS)) expect(b.low).toBeLessThan(b.high);
  });
});

describe("Dashboard-Vorlagen", () => {
  it("leer ergibt keine Widgets", () => expect(templateWidgets("empty", new Set())).toEqual([]));
  it("nimmt nur Widgets mit vorhandenen Daten (Ringe, Schlaf und Workouts brauchen keinen Typ)", () => {
    const w = templateWidgets("fitness", new Set(["HKQuantityTypeIdentifierStepCount"]));
    expect(w.map((x) => x.kind)).toEqual(["bar", "activity_rings", "workouts"]);
    expect(templateWidgets("sleep", new Set()).map((x) => x.kind)).toEqual(["sleep"]);
    expect(templateWidgets("heart", new Set()).length).toBe(0);
  });
});

describe("Farben", () => {
  it("jeder Bereich hat eine Farbe, Unbekanntes fällt auf den Akzent zurück", () => {
    expect(toneColor("heart")).toMatch(/^#[0-9a-f]{6}$/i);
    expect(toneColor("gibt-es-nicht")).toBe(toneColor("accent"));
    expect(toneColor(undefined)).toBe(toneColor("accent"));
  });
  it("Seitenfarbe folgt dem Pfad", () => {
    expect(toneForPath("/gesundheit/schlaf")).toBe("sleep");
    expect(toneForPath("/gesundheit/x")).toBe("heart");
    expect(toneForPath("/aktivitaeten/1")).toBe("activity");
    expect(toneForPath("/")).toBe("accent");
  });
});
