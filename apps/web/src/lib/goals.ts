import { useQuery } from "@tanstack/react-query";
import { api } from "./api";

export type GoalPeriod = "day" | "week" | "month";
export type Comparison = "gte" | "lte";

export interface Goal { id: string; metric: string; period: GoalPeriod; target: number; comparison: Comparison; enabled: boolean; created_at: string }
export interface PeriodResult { period_start: string; period_end: string; value: number | null; target: number; progress_pct: number; achieved: boolean; has_data: boolean }
export interface GoalProgress extends Goal { unit: string | null; current: PeriodResult; history: PeriodResult[] }

export const GOALS_KEY = ["goals"] as const;
export const PROGRESS_KEY = ["goals", "progress"] as const;
export const useGoals = () => useQuery({ queryKey: GOALS_KEY, queryFn: () => api<Goal[]>("/goals") });
export const useGoalProgress = () => useQuery({ queryKey: PROGRESS_KEY, queryFn: () => api<GoalProgress[]>("/goals/progress") });

/** Fortschritt in % für die Anzeige (0–100). «Höchstens»-Ziele gelten als erfüllt, solange der Wert darunter liegt. */
export function progressPercent(comparison: Comparison, target: number, value: number | null): number {
  if (value === null) return 0;
  if (comparison === "lte") return value <= target ? 100 : value > 0 ? Math.round((target / value) * 1000) / 10 : 0;
  return target > 0 ? Math.max(0, Math.min(100, Math.round((value / target) * 1000) / 10)) : 100;
}

export function isAchieved(comparison: Comparison, target: number, value: number | null): boolean {
  return value !== null && (comparison === "lte" ? value <= target : value >= target);
}

/** Einheit nur anzeigen, wenn sie etwas aussagt (HealthKit-«count» entfällt). */
export function unitLabel(unit: string | null | undefined): string {
  if (!unit || unit === "count") return "";
  return unit === "percent" ? "%" : unit === "count/min" ? "/min" : unit;
}
