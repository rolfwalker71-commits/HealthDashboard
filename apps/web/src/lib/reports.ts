import { useQuery } from "@tanstack/react-query";
import { ApiError, api, getToken, refreshAccess } from "./api";
import { formatNumber } from "./format";

export type ReportKind = "weekly" | "monthly" | "custom";
export type Direction = "up" | "down" | "flat";

export interface ReportSummary {
  id: string; kind: ReportKind; title: string; period_start: string; period_end: string; created_at: string;
  status: string; data_as_of: string | null; has_ai_comment: boolean; automatic: boolean;
}
export interface Missing { period_days: number; days_with_data: number; missing_days: number; missing_dates: string[] }
type Daily = { daily: [string, number][] };
export interface TrendRow { metric: string; current: number | null; previous: number | null; unit: string; change_pct: number | null; direction: Direction | null }
export interface SportRow { activity: string; count: number; distance_km: number; duration_min: number; energy_kcal: number }
export interface ReportData {
  version: number; kind: ReportKind;
  period: { start: string; end: string; days: number };
  previous_period: { start: string; end: string };
  timezone: string; data_as_of: string | null;
  metrics: {
    steps: Missing & Daily & { total: number | null; avg_per_day: number | null };
    active_energy: Missing & Daily & { total: number | null; avg_per_day: number | null };
    resting_hr: Missing & Daily & { mean: number | null; min: number | null; max: number | null };
    hrv: Missing & Daily & { mean: number | null; min: number | null; max: number | null };
    weight: Missing & Daily & { first: number | null; last: number | null; change: number | null; mean: number | null };
    sleep: Missing & Daily & { nights: number; avg_asleep_h: number | null; avg_efficiency: number | null; regularity: number | null };
    workouts: { total: Omit<SportRow, "activity">; by_sport: SportRow[] };
    rings: Missing & { move_days: number; exercise_days: number; stand_days: number; all_days: number };
  };
  trends: TrendRow[];
  missing: { metric: string; missing_days: number; days_with_data: number; period_days: number; no_data: boolean }[];
}
export interface Report extends ReportSummary { data: ReportData; ai_comment: string | null }
export interface Schedule { kind: "weekly" | "monthly"; enabled: boolean; include_ai: boolean; last_run_at?: string | null }

export const useReports = () => useQuery({ queryKey: ["reports"], queryFn: () => api<ReportSummary[]>("/reports") });
export const useReport = (id: string | undefined) =>
  useQuery({ queryKey: ["reports", id], queryFn: () => api<Report>(`/reports/${id}`), enabled: !!id });
export const useSchedules = () =>
  useQuery({ queryKey: ["reports", "schedules"], queryFn: () => api<{ schedules: Schedule[] }>("/reports/schedules") });

export const MAX_CUSTOM_DAYS = 400;
export type RangeProblem = "missing" | "order" | "tooLong" | "future" | null;

/** Prüft einen frei gewählten Berichtszeitraum (ISO-Tage) wie der Server: Start/Ende, Reihenfolge, höchstens 400 Tage, nicht in der Zukunft. */
export function validateCustomRange(start: string, end: string, today: string): RangeProblem {
  if (!start || !end) return "missing";
  if (end < start) return "order";
  if (end > today) return "future";
  const days = Math.round((Date.parse(`${end}T00:00:00Z`) - Date.parse(`${start}T00:00:00Z`)) / 86_400_000) + 1;
  return days > MAX_CUSTOM_DAYS ? "tooLong" : null;
}

/** «+25 %», «-3.2 %», «±0 %»: Schweizer Zahlenformat mit Vorzeichen. */
export function formatChange(pct: number | null | undefined): string {
  if (pct === null || pct === undefined) return "–";
  if (pct === 0) return "±0 %";
  return `${pct > 0 ? "+" : ""}${formatNumber(pct, 1)} %`;
}

export function formatHours(h: number | null | undefined): string {
  if (h === null || h === undefined) return "–";
  const m = Math.round(h * 60);
  return `${Math.floor(m / 60)} h ${String(m % 60).padStart(2, "0")} min`;
}

async function authHeaders(): Promise<Record<string, string>> {
  const token = getToken() ?? (await refreshAccess());
  return { "X-Requested-With": "health-web", ...(token ? { Authorization: `Bearer ${token}` } : {}) };
}

export function filenameFrom(disposition: string | null, fallback: string): string {
  const m = /filename="?([^";]+)"?/i.exec(disposition ?? "");
  return m?.[1] ?? fallback;
}

/** Lädt PDF/CSV/JSON mit Auth-Header als Blob und startet den Download (der Token gehört nie in eine URL). */
export async function downloadReport(id: string, format: "pdf" | "csv" | "json"): Promise<void> {
  const r = await fetch(`/api/v1/reports/${id}/${format}`, { headers: await authHeaders(), credentials: "same-origin" });
  if (!r.ok) throw new ApiError(r.status, r.statusText);
  const blob = await r.blob();
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = filenameFrom(r.headers.get("content-disposition"), `bericht.${format}`);
  a.click();
  URL.revokeObjectURL(a.href);
}

/** Alle Kalendertage von `start` bis `end` (ISO) mit dem Wert des Tages oder `null` – Tage ohne Messung bleiben Lücken, nie 0. */
export function dailySeries(daily: [string, number][], start: string, end: string): [string, number | null][] {
  const by = new Map(daily);
  const out: [string, number | null][] = [];
  for (let t = Date.parse(`${start}T00:00:00Z`); t <= Date.parse(`${end}T00:00:00Z`); t += 86_400_000) {
    const d = new Date(t).toISOString().slice(0, 10);
    out.push([d, by.get(d) ?? null]);
  }
  return out;
}
