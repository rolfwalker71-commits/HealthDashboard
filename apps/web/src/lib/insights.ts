import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "./api";

export type FormKey = "resting_hr" | "hrv" | "sleep" | "steps";
export interface FormComponent {
  key: FormKey; type: string; value: number; baseline: number; delta_pct: number | null;
  score: number; better: boolean; worse: boolean; day: string;
}
export interface DailyForm {
  date: string; score: number | null; previous_score: number | null; components: FormComponent[];
  signals: { metric: string; direction: "up" | "down"; z: number }[]; note: string;
}
export interface LoadWeek { week: string; count: number; minutes: number; distance_km: number; energy_kcal: number; load: number }
export interface TrainingLoad {
  weeks: LoadWeek[]; acute_load: number; chronic_load: number; ratio: number | null;
  status: "unknown" | "low" | "optimal" | "high" | "very_high"; rest_days_7d: number; method: string;
}
export interface CorrelationItem { a: string; b: string; lag: number; r: number; n: number; p: number }
export interface WeeklySummary {
  week_start: string; week_end: string; steps_total: number | null; steps_avg: number | null; steps_prev_avg: number | null;
  sleep_avg_h: number | null; resting_hr_avg: number | null; resting_hr_prev: number | null; workouts: number | null; workout_minutes: number | null;
}
export type CheckupSeverity = "positive" | "info" | "notice" | "attention";
export type CheckupArea = "heart" | "recovery" | "respiratory" | "sleep" | "activity" | "training" | "body" | "mobility" | "hearing" | "data";
export interface CheckupFinding {
  id: string; area: CheckupArea; kind: string; severity: CheckupSeverity; metrics: string[]; types: string[];
  evidence: Record<string, string | number | boolean | null>; advice: string[]; see_doctor: boolean;
}
export interface CheckupArea_ { area: CheckupArea; status: "ok" | "notice" | "attention" | "no_data"; metrics_checked: number }
export interface Checkup {
  date: string; findings: CheckupFinding[]; areas: CheckupArea_[];
  coverage: { metrics_total: number; metrics_with_data: number; metrics_evaluated: number }; note: string;
}
export interface Annotation { id: string; day: string; title: string; note: string | null; color: string | null; created_at: string }

const quiet = { retry: false, staleTime: 5 * 60_000 } as const;

export const useDailyForm = () => useQuery({ queryKey: ["insights", "form"], queryFn: () => api<DailyForm>("/insights/daily-form"), ...quiet });
export const useTrainingLoad = () => useQuery({ queryKey: ["insights", "load"], queryFn: () => api<TrainingLoad>("/insights/training-load?weeks=12"), ...quiet });
export const useCorrelationScan = () =>
  useQuery({ queryKey: ["insights", "corr"], queryFn: () => api<{ items: CorrelationItem[]; days: number }>("/insights/correlations?days=90"), ...quiet });
export const useWeeklySummary = () => useQuery({ queryKey: ["insights", "week"], queryFn: () => api<WeeklySummary>("/insights/weekly-summary"), ...quiet });

export const useCheckup = () => useQuery({ queryKey: ["insights", "checkup"], queryFn: () => api<Checkup>("/insights/checkup"), ...quiet });

export const useAnnotations = (from?: string, to?: string) =>
  useQuery({
    queryKey: ["annotations", from, to],
    queryFn: () => api<Annotation[]>(`/annotations?${from ? `from=${from}&` : ""}${to ? `to=${to}` : ""}`),
    retry: false, staleTime: 60_000,
  });

export function useAnnotationMutations() {
  const qc = useQueryClient();
  const done = () => void qc.invalidateQueries({ queryKey: ["annotations"] });
  return {
    create: useMutation({ mutationFn: (b: { day: string; title: string; note?: string | null; color?: string | null }) => api<Annotation>("/annotations", { body: b }), onSuccess: done }),
    remove: useMutation({ mutationFn: (id: string) => api(`/annotations/${id}`, { method: "DELETE" }), onSuccess: done }),
  };
}

/** Vorperiode gleicher Länge direkt vor [from, to] (ISO-Tage). */
export function previousPeriod(from: string, to: string): { from: string; to: string; shiftDays: number } {
  const f = new Date(`${from}T12:00:00Z`), t = new Date(`${to}T12:00:00Z`);
  const days = Math.round((t.getTime() - f.getTime()) / 86_400_000) + 1;
  const pt = new Date(f); pt.setUTCDate(pt.getUTCDate() - 1);
  const pf = new Date(pt); pf.setUTCDate(pf.getUTCDate() - (days - 1));
  const iso = (d: Date) => d.toISOString().slice(0, 10);
  return { from: iso(pf), to: iso(pt), shiftDays: days };
}

/** Prozentuale Veränderung; null, wenn keine sinnvolle Basis. */
export function changePct(current: number | null | undefined, base: number | null | undefined): number | null {
  if (current == null || base == null || base === 0 || !Number.isFinite(current) || !Number.isFinite(base)) return null;
  return ((current - base) / Math.abs(base)) * 100;
}

/** Richtwerte für Erwachsene (nur Orientierung, keine medizinische Beurteilung); Einheiten wie in der Anzeige. */
export const REFERENCE_BANDS: Record<string, { low: number; high: number }> = {
  HKQuantityTypeIdentifierRestingHeartRate: { low: 60, high: 100 },
  HKQuantityTypeIdentifierRespiratoryRate: { low: 12, high: 20 },
};

/** Indizes von Messwerten, die mehr als `k` Standardabweichungen vom Mittel entfernt liegen (ab 20 Werten). */
export function outlierIndexes(values: (number | null)[], k = 2.5): number[] {
  const v = values.filter((x): x is number => x !== null);
  if (v.length < 20) return [];
  const mean = v.reduce((a, b) => a + b, 0) / v.length;
  const sd = Math.sqrt(v.reduce((a, b) => a + (b - mean) ** 2, 0) / v.length);
  if (sd === 0) return [];
  return values.flatMap((x, i) => (x !== null && Math.abs(x - mean) > k * sd ? [i] : []));
}
