import { defaultBucket, rangeToDates } from "./range";
import { cycleHeight, cycleWidth, moveItem } from "./layout";
import type { Widget } from "./types";

describe("Zeiträume", () => {
  const now = new Date(2026, 9, 9);
  it("berechnet Von/Bis inklusive heutigem Tag", () => {
    expect(rangeToDates("7d", now)).toEqual({ from: "2026-10-03", to: "2026-10-09" });
    expect(rangeToDates("30d", now).from).toBe("2026-09-10");
    expect(rangeToDates("1y", now).from).toBe("2025-10-10");
    expect(rangeToDates("all", now)).toEqual({ to: "2026-10-09" });
  });
  it("wählt lesbare Standardintervalle", () => {
    expect(defaultBucket("7d")).toBe("day");
    expect(defaultBucket("90d")).toBe("week");
    expect(defaultBucket("1y")).toBe("month");
  });
});

describe("Dashboard-Layout", () => {
  const w = (width: number, height = 1): Widget => ({ kind: "bar", config: {}, width, height });
  it("verschiebt Elemente ohne das Original zu verändern", () => {
    const l = ["a", "b", "c"];
    expect(moveItem(l, 0, 2)).toEqual(["b", "c", "a"]);
    expect(l).toEqual(["a", "b", "c"]);
    expect(moveItem(l, 5, 0)).toBe(l);
  });
  it("schaltet Breite und Höhe zyklisch weiter", () => {
    expect([1, 2, 3].map((x) => cycleWidth(w(x)).width)).toEqual([2, 3, 1]);
    expect([1, 2].map((x) => cycleHeight(w(1, x)).height)).toEqual([2, 1]);
  });
});
