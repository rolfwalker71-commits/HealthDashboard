// Reine Logik für Verläufe in Listen und Kacheln (ohne React), gut testbar.
import type { CatalogType, SeriesPoint } from "./types";
import { changePct } from "./insights";

export type SparkRange = "7d" | "30d" | "90d" | "1y";
export const SPARK_RANGES: SparkRange[] = ["7d", "30d", "90d", "1y"];
export const SPARK_DAYS: Record<SparkRange, number> = { "7d": 7, "30d": 30, "90d": 90, "1y": 365 };
/** Tage vor dem letzten Wert, an denen sich Abweichung und üblicher Bereich orientieren (wie die Tagesform). */
export const BASELINE_DAYS = 28;
const MIN_BASELINE = 7;

const day = (d: Date) => d.toLocaleDateString("sv-SE");

/** Alle Kalendertage von `from` bis `to` (ISO, inklusive). */
export function daysBetween(from: string, to: string): string[] {
  const out: string[] = [];
  const d = new Date(`${from}T12:00:00`), end = new Date(`${to}T12:00:00`);
  for (let i = 0; d <= end && i < 4000; i++) { out.push(day(d)); d.setDate(d.getDate() + 1); }
  return out;
}

/** Zeitraum für eine Verlaufsabfrage: mindestens `BASELINE_DAYS + 1` Tage, damit Abweichung und Band berechenbar bleiben. */
export function fetchWindow(range: SparkRange, now = new Date()): { from: string; to: string; show: number } {
  const show = SPARK_DAYS[range];
  const span = Math.max(show, BASELINE_DAYS + 1);
  const from = new Date(now);
  from.setDate(from.getDate() - (span - 1));
  return { from: day(from), to: day(now), show };
}

/** Anzeigewert eines Tagespunkts; Kategorien ohne Summe zählen Ereignisse je Tag. */
export function sparkValue(p: SeriesPoint, spec: CatalogType | undefined): number | null {
  if (!spec) return p.avg ?? p.sum;
  if (spec.aggregation === "sum") return p.sum;
  if (spec.aggregation === "none") return p.sum ?? p.count;
  return p.avg;
}

/** Dichte Reihe über alle Tage (fehlende Tage = null). */
export function denseSeries(points: SeriesPoint[], spec: CatalogType | undefined, days: string[]): (number | null)[] {
  const byDay = new Map(points.map((p) => [p.bucket.slice(0, 10), sparkValue(p, spec)]));
  return days.map((d) => byDay.get(d) ?? null);
}

export interface SparkStats {
  lastIdx: number;
  last: number | null;
  mean: number | null;
  pct: number | null;
  band: [number, number] | null;
  z: number | null;
  partial: boolean;
  count: number;
}

const quantile = (sorted: number[], p: number) => {
  const k = (sorted.length - 1) * p, f = Math.floor(k);
  return sorted[f] + (sorted[Math.min(f + 1, sorted.length - 1)] - sorted[f]) * (k - f);
};

/**
 * Kennzahlen zum letzten Wert gegenüber den bis zu 28 Tagen davor.
 * `partialLast`: der letzte Tag ist noch nicht vollständig (z. B. Schritte von heute) -> keine Abweichung.
 */
export function sparkStats(values: (number | null)[], partialLast = false): SparkStats {
  let lastIdx = -1;
  for (let i = values.length - 1; i >= 0; i--) if (values[i] !== null) { lastIdx = i; break; }
  const count = values.filter((v) => v !== null).length;
  if (lastIdx < 0) return { lastIdx, last: null, mean: null, pct: null, band: null, z: null, partial: false, count };
  const last = values[lastIdx] as number;
  const prior = values.slice(Math.max(0, lastIdx - BASELINE_DAYS), lastIdx).filter((v): v is number => v !== null);
  const partial = partialLast && lastIdx === values.length - 1;
  if (prior.length < MIN_BASELINE) return { lastIdx, last, mean: null, pct: null, band: null, z: null, partial, count };
  const mean = prior.reduce((a, b) => a + b, 0) / prior.length;
  const sd = Math.sqrt(prior.reduce((a, b) => a + (b - mean) ** 2, 0) / prior.length);
  const sorted = [...prior].sort((a, b) => a - b);
  return {
    lastIdx, last, mean, count, partial,
    pct: partial ? null : changePct(last, mean),
    band: [quantile(sorted, 0.25), quantile(sorted, 0.75)],
    z: partial || sd === 0 ? null : (last - mean) / sd,
  };
}

/** Index des nächsten vorhandenen Werts zu `i` (für Hover über Lücken), -1 wenn keiner. */
export function nearestIndex(values: (number | null)[], i: number): number {
  if (values.length === 0) return -1;
  const c = Math.min(values.length - 1, Math.max(0, i));
  if (values[c] !== null) return c;
  for (let d = 1; d < values.length; d++) {
    if (c - d >= 0 && values[c - d] !== null) return c - d;
    if (c + d < values.length && values[c + d] !== null) return c + d;
  }
  return -1;
}

export interface Ranked { type: string; z: number; pct: number | null }
/** Die auffälligsten Messwerte heute: grösste Abweichung vom eigenen Schnitt (|z| >= `minAbsZ`). */
export function rankUnusual(items: { type: string; stats: SparkStats }[], limit = 4, minAbsZ = 1): Ranked[] {
  return items
    .flatMap((i) => (i.stats.z !== null && Math.abs(i.stats.z) >= minAbsZ ? [{ type: i.type, z: i.stats.z, pct: i.stats.pct }] : []))
    .sort((a, b) => Math.abs(b.z) - Math.abs(a.z))
    .slice(0, limit);
}

/** +1: höher ist (meist) besser, -1: tiefer ist besser, 0: wertfrei. Nur dort, wo es allgemein anerkannt ist. */
const DIRECTION: Record<string, 1 | -1> = {
  RestingHeartRate: -1, HeartRateVariabilitySDNN: 1, HeartRateRecoveryOneMinute: 1, VO2Max: 1, OxygenSaturation: 1,
  StepCount: 1, ActiveEnergyBurned: 1, AppleExerciseTime: 1, AppleStandTime: 1, FlightsClimbed: 1, DistanceWalkingRunning: 1,
  TimeInDaylight: 1, HeartRateVariabilityRMSSD: 1, WalkingSpeed: 1, AppleWalkingSteadiness: 1, SixMinuteWalkTestDistance: 1,
  WalkingAsymmetryPercentage: -1, WalkingDoubleSupportPercentage: -1, AppleSleepingBreathingDisturbances: -1,
};
export function goodDirection(type: string): 1 | -1 | 0 {
  return DIRECTION[type.replace(/^HK\w+?Identifier/, "")] ?? 0;
}
export type DeltaTone = "good" | "bad" | "neutral";
export function deltaTone(pct: number | null, direction: 1 | -1 | 0): DeltaTone {
  if (pct === null || Math.abs(pct) < 0.5 || direction === 0) return "neutral";
  return pct * direction > 0 ? "good" : "bad";
}

/** Kürzel einer HealthKit-Kennung (Schlüssel im Erklärlexikon): «HKQuantityTypeIdentifierStepCount» -> «StepCount». */
export const typeKey = (id: string) => id.replace(/^HK\w+?Identifier/, "");

/** Farbton einer Messgrösse: HRV hat eine eigene Farbe, sonst die Gruppe. */
export function toneOfType(id: string, group: string | undefined): string {
  return typeKey(id) === "HeartRateVariabilitySDNN" ? "hrv" : (group ?? "accent");
}
