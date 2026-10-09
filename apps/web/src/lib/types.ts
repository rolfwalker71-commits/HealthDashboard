export interface User {
  id: string; email: string; display_name: string; role: "admin" | "member";
  locale: "de-CH" | "en"; timezone: string; is_active: boolean; created_at: string;
}
export interface CatalogType {
  id: string; kind: string; group: string; unit: string | null; aggregation: "sum" | "avg" | "latest" | "none";
  sync: "sync" | "adapter" | "local_only"; sensitive: boolean; name: { de: string; en: string }; note?: string;
}
export interface Catalog { version: number; types: CatalogType[] }
export interface TypeSummary { type: string; count: number; first_at: string; last_at: string }
export interface SeriesPoint {
  bucket: string; count: number; days: number; sum: number | null; min: number | null; max: number | null;
  avg: number | null; duration_s: number | null;
}
export interface Series { type: string; unit: string | null; aggregation: string; bucket: string; points: SeriesPoint[] }
export interface Latest { type: string; value: number | null; unit: string | null; category_value: number | null; at: string; source_name: string | null }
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
  devices: { device_id: string; name: string; last_synced_at: string | null; sample_count: number }[];
  last_error: { id: string; device_id: string | null; data_type: string | null; message: string; occurred_at: string } | null;
}
export interface Invitation { id: string; email: string; role: string; family_id: string | null; expires_at: string; accepted_at: string | null }
export interface Family { id: string; name: string; created_at: string }
