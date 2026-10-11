import type { CatalogType, SeriesPoint } from "./types";
import { formatNumber } from "./format";

export type Lang = "de" | "en";

export function typeName(t: CatalogType | undefined, id: string, lang: Lang): string {
  return t?.name[lang] ?? id.replace(/^HK\w+?Identifier/, "");
}

const DISTANCE = new Set([
  "HKQuantityTypeIdentifierDistanceWalkingRunning", "HKQuantityTypeIdentifierDistanceCycling",
  "HKQuantityTypeIdentifierDistanceSwimming", "HKQuantityTypeIdentifierDistanceWheelchair",
  "HKQuantityTypeIdentifierDistanceDownhillSnowSports",
]);

const LABEL: Record<string, string> = {
  "count/min": "/min", degC: "°C", "m/s": "m/s", "mL/kg/min": "mL/kg/min", dBASPL: "dB(A)", percent: "%",
  "kcal/kg/hr": "kcal/kg/h", uS: "µS", count: "",
};

/** Anzeigeeinheit zu einer Katalog- oder Server-Einheit (z. B. «count/min» → «/min»). */
export function unitLabel(unit: string | null | undefined): string {
  return unit ? (LABEL[unit] ?? unit) : "";
}

/** Wandelt HealthKit-Rohwerte in Anzeigewerte um (Anteile -> Prozent, Distanzen -> km). */
export function displayValue(type: CatalogType | undefined, id: string, v: number): { value: number; unit: string } {
  const unit = type?.unit ?? null;
  if (unit === "percent") return { value: v * 100, unit: "%" };
  if (DISTANCE.has(id) && Math.abs(v) >= 1000) return { value: v / 1000, unit: "km" };
  if (unit === "m" && id.includes("Height")) return { value: v * 100, unit: "cm" };
  if (unit === "m" && id.includes("WaistCircumference")) return { value: v * 100, unit: "cm" };
  return { value: v, unit: unit ? (LABEL[unit] ?? unit) : "" };
}

export function formatValue(type: CatalogType | undefined, id: string, v: number | null | undefined): string {
  if (v === null || v === undefined) return "–";
  const { value, unit } = displayValue(type, id, v);
  const digits = Math.abs(value) >= 100 ? 0 : Math.abs(value) >= 10 ? 1 : 2;
  return `${formatNumber(value, digits)}${unit ? ` ${unit}` : ""}`;
}

/** Zahl und Einheit getrennt (für grosse Kennzahlen mit kleiner Einheit). */
export function valueParts(type: CatalogType | undefined, id: string, v: number | null | undefined): { num: string; unit: string } {
  if (v === null || v === undefined) return { num: "–", unit: "" };
  const { value, unit } = displayValue(type, id, v);
  const digits = Number.isInteger(value) || Math.abs(value) >= 100 ? 0 : Math.abs(value) >= 10 ? 1 : 2;
  return { num: formatNumber(value, digits), unit };
}

export type Stat = "sum" | "avg" | "min" | "max" | "latest";

export function pointValue(p: SeriesPoint, stat: Stat): number | null {
  if (stat === "sum") return p.sum;
  if (stat === "min") return p.min;
  if (stat === "max") return p.max;
  return p.avg;
}

/** Standardstatistik: kumulative Typen summieren, andere mitteln. */
export function defaultStat(type: CatalogType | undefined): Stat {
  return type?.aggregation === "sum" ? "sum" : "avg";
}

export const GROUP_ORDER = ["heart", "activity", "sleep", "body", "mobility", "respiratory", "nutrition", "audio", "mindfulness", "reproductive", "symptoms", "other"];
