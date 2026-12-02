export interface User {
  id: string; email: string; display_name: string; role: "admin" | "member";
  locale: "de-CH" | "en"; timezone: string; is_active: boolean; created_at: string;
}
export interface CatalogType {
  id: string; kind: string; group: string; unit: string | null; aggregation: "sum" | "avg" | "latest" | "none";
  sync: "sync" | "adapter" | "local_only"; sensitive: boolean; name: { de: string; en: string }; note?: string;
}
export interface Catalog { version: number; types: CatalogType[] }
export interface TypeSummary { type: string; count: number; first_at: string; last_at: string; origins?: string[] }
export interface SeriesPoint {
  bucket: string; count: number; days: number; sum: number | null; min: number | null; max: number | null;
  avg: number | null; duration_s: number | null;
}
export interface Series { type: string; unit: string | null; aggregation: string; bucket: string; points: SeriesPoint[]; origins?: string[] }
export interface Latest { type: string; value: number | null; unit: string | null; category_value: number | null; at: string; source_name: string | null; origin?: string }
export type WidgetKind = "metric" | "trend" | "bar" | "number" | "sleep" | "workouts" | "goal" | "activity_rings" | "text";
export type WidgetConfig = Record<string, string | number | boolean | null>;
export interface Widget { id?: string; kind: WidgetKind; title?: string | null; config: WidgetConfig; width: number; height: number; position?: number }
export interface Dashboard { id: string; name: string; position: number; widgets: (Widget & { id: string })[] }
export interface Device {
  id: string; name: string; platform: string; model: string | null; app_version: string | null;
  created_at: string; last_seen_at: string | null; revoked_at: string | null;
}
export interface SessionInfo { chain_id: string; device_id: string | null; user_agent: string | null; created_at: string; expires_at: string }
export interface SyncState { data_type: string; history_complete: boolean; sample_count: number; deleted_count: number; last_synced_at: string | null }
export interface SyncStatus {
  total_samples: number; last_synced_at: string | null; types_with_data: number; states: SyncState[];
  devices: { device_id: string; name: string; last_synced_at: string | null; sample_count: number; platform?: string }[];
  last_error: { id: string; device_id: string | null; data_type: string | null; message: string; occurred_at: string } | null;
}
export interface Invitation { id: string; email: string; role: string; family_id: string | null; expires_at: string; accepted_at: string | null }
export interface Family { id: string; name: string; created_at: string }

export interface WorkoutSummary {
  id: string; activity_type: number; activity_name: string; start_at: string; end_at: string; duration_s: number;
  distance_m: number | null; energy_kcal: number | null; elevation_gain_m: number | null; avg_hr: number | null;
  max_hr: number | null; indoor: boolean | null; source_name: string | null; has_route: boolean; origins?: string[];
}
export interface Zone { zone: number; label: string; from_bpm: number; to_bpm: number | null; seconds: number }
export interface WorkoutDetail extends WorkoutSummary {
  statistics: { stat_type: string; sum: number | null; avg: number | null; min: number | null; max: number | null; unit: string | null }[];
  zones: Zone[]; max_hr_setting: number;
}
export interface RouteProfilePoint { d: number; t: number; alt: number | null; speed: number | null; hr: number | null; lat: number; lon: number }
export interface Split { km: number; duration_s: number; pace_s_per_km: number | null; avg_hr: number | null }
export interface RouteData {
  distance_m: number; ascent_m: number; descent_m: number; bounds: [number, number, number, number] | null;
  profile: RouteProfilePoint[]; splits: Split[]; coordinates: [number, number][]; start: [number, number] | null; end: [number, number] | null;
}
export interface WorkoutsSummaryData {
  group: string;
  rows: { period: string; activity: string; count: number; duration_s: number; distance_m: number; energy_kcal: number; ascent_m: number }[];
  totals: { activity: string; count: number; duration_s: number; distance_m: number; energy_kcal: number; ascent_m: number }[];
}
export interface CompareData {
  max_hr: number;
  items: { workout: WorkoutSummary; zones: Zone[]; splits: Split[]; pace_s_per_km: number | null; avg_speed_kmh: number | null }[];
}
export interface SleepNight {
  origins?: string[];
  date: string; source: string | null; bed_start: string | null; bed_end: string | null; sleep_start: string | null; wake: string | null;
  in_bed_s: number; asleep_s: number; awake_s: number; core_s: number; deep_s: number; rem_s: number; unspecified_s: number;
  efficiency: number | null; nap_s: number; avg_hr?: number | null; min_hr?: number | null; resp_rate?: number | null; wrist_temp?: number | null;
  segments?: { start: string; end: string; stage: number }[];
}
export interface SleepOverview {
  nights: SleepNight[];
  summary: { nights: number; avg_asleep_s: number | null; avg_efficiency: number | null };
  regularity: { nights: number; bedtime_sd_min: number | null; wake_sd_min: number | null; score: number | null };
}
export interface Ring { day: string; active_energy_kcal: number | null; active_energy_goal: number | null; exercise_min: number | null; exercise_goal: number | null; stand_hours: number | null; stand_goal: number | null }
export interface AnalysisSeries { bucket: string; buckets: string[]; series: { type: string; stat: string; unit: string | null; values: (number | null)[] }[] }
export interface AnalysisStats {
  type: string; stat: string; n: number; min: number | null; max: number | null; mean: number | null; median: number | null; sum: number | null; stddev: number | null;
  trend_slope_per_interval: number | null; trend_total_change: number | null; trend_r2: number | null; half_change_ratio: number | null;
  intervals_with_data: number; first: string | null; last: string | null;
}
export interface Correlation {
  a: string; b: string; n: number; lag: number; enough_data: boolean; pearson: number | null; spearman: number | null; p_value: number | null;
  note: string; points?: { x: number; y: number }[];
}
export interface VirtualSeries { id: string; name: { de: string; en: string }; unit: string; agg: string }
