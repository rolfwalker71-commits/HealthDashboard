import { useQuery } from "@tanstack/react-query";
import { api } from "./api";

export const NOTIFICATION_KINDS = ["sync_problem", "import_error", "report_ready", "goal_progress", "goal_achieved", "trend", "admin_message", "weekly_summary", "checkup", "checkup_report"] as const;
export type NotificationKind = (typeof NOTIFICATION_KINDS)[number];

export interface AppNotification {
  id: string; kind: NotificationKind; title: string; body: string; data: Record<string, unknown>; created_at: string; read_at: string | null;
}
export interface KindSetting { kind: NotificationKind; enabled: boolean; push: boolean }
export interface NotificationSettings { kinds: KindSetting[]; subscriptions: number }

export const UNREAD_KEY = ["notifications", "unread"] as const;

/** Ungelesen-Zähler für die Glocke; wird regelmässig und beim Zurückkehren in den Tab aktualisiert. */
export const useUnreadCount = () =>
  useQuery({ queryKey: UNREAD_KEY, queryFn: () => api<{ count: number }>("/notifications/unread-count"), refetchInterval: 60_000, retry: false, staleTime: 15_000 });

export const useNotifications = (unreadOnly: boolean) =>
  useQuery({ queryKey: ["notifications", "list", unreadOnly], queryFn: () => api<AppNotification[]>(`/notifications${unreadOnly ? "?unread=true" : ""}`) });

export const useNotificationSettings = () =>
  useQuery({ queryKey: ["notifications", "settings"], queryFn: () => api<NotificationSettings>("/notifications/settings") });

/** Zähler für die Anzeige: «99+» ab 100. */
export function badgeText(count: number): string {
  return count > 99 ? "99+" : String(count);
}

/** Ziel in der App, zu dem eine Benachrichtigung führt (nur interne Pfade). */
export function notificationLink(n: Pick<AppNotification, "kind" | "data">): string | null {
  switch (n.kind) {
    case "report_ready": return typeof n.data.report_id === "string" ? `/berichte/${encodeURIComponent(n.data.report_id)}` : "/berichte";
    case "goal_progress":
    case "goal_achieved": return "/ziele";
    case "sync_problem":
    case "import_error": return "/einstellungen";
    case "weekly_summary":
    case "checkup":
    case "checkup_report": return "/";
    default: return null;
  }
}
