import { isoDay } from "./format";

export type RangeKey = "7d" | "30d" | "90d" | "1y" | "all";
export type Bucket = "day" | "week" | "month" | "year";
export const RANGES: RangeKey[] = ["7d", "30d", "90d", "1y", "all"];
export const BUCKETS: Bucket[] = ["day", "week", "month", "year"];

const DAYS: Record<Exclude<RangeKey, "all">, number> = { "7d": 7, "30d": 30, "90d": 90, "1y": 365 };

export function rangeToDates(range: RangeKey, now = new Date()): { from?: string; to: string } {
  const to = isoDay(now);
  if (range === "all") return { to };
  const from = new Date(now);
  from.setDate(from.getDate() - (DAYS[range] - 1));
  return { from: isoDay(from), to };
}

/** Sinnvolles Standardintervall je Zeitraum, damit Diagramme lesbar bleiben. */
export function defaultBucket(range: RangeKey): Bucket {
  return range === "7d" || range === "30d" ? "day" : range === "90d" ? "week" : range === "1y" ? "month" : "month";
}
