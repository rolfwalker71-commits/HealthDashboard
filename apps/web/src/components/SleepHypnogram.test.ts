import { BRIDGE_MS, cleanSegments, connectors, hourTicks } from "./SleepHypnogram";

describe("Schlafphasen-Zeitleiste", () => {
  it("nimmt Zeitstempel mit Mikrosekunden und Offset und sortiert nach Beginn", () => {
    const s = cleanSegments([
      { start: "2026-10-10T23:30:00.123456+00:00", end: "2026-10-11T00:10:00.123456+00:00", stage: 4 },
      { start: "2026-10-10T22:00:00Z", end: "2026-10-10T23:30:00Z", stage: 3 },
    ]);
    expect(s.map((x) => x.stage)).toEqual([3, 4]);
    expect(s[1].b - s[1].a).toBe(40 * 60_000);
  });
  it("verwirft ungültige, leere und unbekannte Segmente, ohne abzustürzen", () => {
    expect(cleanSegments(undefined)).toEqual([]);
    expect(cleanSegments([
      { start: "kaputt", end: "2026-10-11T00:00:00Z", stage: 3 },
      { start: "2026-10-11T01:00:00Z", end: "2026-10-11T00:00:00Z", stage: 3 },
      { start: "2026-10-11T00:00:00Z", end: "2026-10-11T01:00:00Z", stage: 9 },
    ])).toEqual([]);
  });
  it("setzt volle Stunden, bei langen Nächten mit grösserem Abstand", () => {
    const h = 3_600_000, t0 = Date.UTC(2026, 9, 10, 22, 20);
    expect(hourTicks(t0, t0 + 4 * h).length).toBe(4); // kurze Phase: stündlich
    expect(hourTicks(t0, t0 + 8 * h)[0]).toBe(Date.UTC(2026, 9, 10, 23, 0));
    expect(hourTicks(t0, t0 + 8 * h).every((t, i, a) => i === 0 || t - a[i - 1] === 2 * h)).toBe(true); // typische Nacht: alle 2 Stunden
    expect(hourTicks(t0, t0 + 16 * h).every((t, i, a) => i === 0 || t - a[i - 1] === 4 * h)).toBe(true);
  });
  it("verbindet Phasenwechsel auch über kleine Lücken, aber nicht über lange Pausen und nicht bei gleicher Phase", () => {
    const m = 60_000;
    const segs = [
      { a: 0, b: 30 * m, stage: 3 },
      { a: 30 * m, b: 40 * m, stage: 5 },            // angrenzend
      { a: 43 * m, b: 60 * m, stage: 3 },            // Lücke 3 min: wird überbrückt
      { a: 60 * m, b: 70 * m, stage: 3 },            // gleiche Phase: keine Linie
      { a: 70 * m + BRIDGE_MS + m, b: 80 * m + BRIDGE_MS, stage: 4 }, // Lücke über 10 min: keine Linie
    ];
    expect(connectors(segs)).toEqual([{ at: 30 * m, from: 3, to: 5 }, { at: 43 * m, from: 5, to: 3 }]);
  });
});
