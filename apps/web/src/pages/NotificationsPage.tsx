import { useMutation, useQueryClient } from "@tanstack/react-query";
import { AlertCircle, Bell, CheckCheck, FileText, MessageSquare, Target, Trash2, TrendingUp, CalendarDays, ClipboardCheck, Sparkles } from "lucide-react";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Link, useNavigate } from "react-router-dom";
import { Button, Card, Empty, ErrorBox, PageHeader, Segmented, Spinner } from "../components/ui";
import { api } from "../lib/api";
import { useAuth } from "../lib/auth";
import { formatDateTime } from "../lib/format";
import { notificationLink, useNotifications, type AppNotification, type NotificationKind } from "../lib/notifications";

const ICONS: Record<NotificationKind, typeof Bell> = {
  sync_problem: AlertCircle, import_error: AlertCircle, report_ready: FileText, goal_progress: Target, goal_achieved: Target, trend: TrendingUp, admin_message: MessageSquare, weekly_summary: CalendarDays, checkup: ClipboardCheck, checkup_report: Sparkles,
};

export function NotificationsPage() {
  const { t } = useTranslation();
  const { user } = useAuth();
  const nav = useNavigate();
  const qc = useQueryClient();
  const [unreadOnly, setUnreadOnly] = useState(false);
  const q = useNotifications(unreadOnly);
  const refresh = () => void qc.invalidateQueries({ queryKey: ["notifications"] });
  const read = useMutation({ mutationFn: (id: string) => api(`/notifications/${id}/read`, { method: "POST" }), onSuccess: refresh });
  const readAll = useMutation({ mutationFn: () => api("/notifications/read-all", { method: "POST" }), onSuccess: refresh });
  const del = useMutation({ mutationFn: (id: string) => api(`/notifications/${id}`, { method: "DELETE" }), onSuccess: refresh });
  const tz = user?.timezone ?? "Europe/Zurich";
  const unread = (q.data ?? []).filter((n) => !n.read_at).length;

  const open = (n: AppNotification) => {
    const to = notificationLink(n);
    if (!n.read_at) read.mutate(n.id);
    if (to) nav(to);
  };

  return (
    <div className="space-y-4">
      <PageHeader title={t("notifications.title")} actions={
        <>
          <Button variant="secondary" onClick={() => readAll.mutate()} disabled={readAll.isPending || unread === 0}><CheckCheck className="size-4" aria-hidden />{t("notifications.markAllRead")}</Button>
          <Link to="/einstellungen" className="surface inline-flex min-h-11 items-center rounded-md px-4 text-sm">{t("notifications.settingsLink")}</Link>
        </>} />
      <Segmented label={t("notifications.filter")} value={unreadOnly ? "unread" : "all"} onChange={(v) => setUnreadOnly(v === "unread")}
        options={[{ value: "all", label: t("notifications.filterAll") }, { value: "unread", label: t("notifications.filterUnread") }]} />
      {q.isPending ? <Spinner /> : q.isError ? <ErrorBox error={q.error} /> : q.data.length === 0 ? <Empty>{unreadOnly ? t("notifications.emptyUnread") : t("notifications.empty")}</Empty> : (
        <ul className="space-y-2" aria-label={t("notifications.title")}>
          {q.data.map((n) => {
            const Icon = ICONS[n.kind] ?? Bell;
            const link = notificationLink(n);
            return (
              <li key={n.id}>
                <Card className="flex gap-3" data-unread={!n.read_at}>
                  <Icon className={`mt-0.5 size-5 shrink-0 ${n.read_at ? "muted" : "text-brand-600"}`} aria-hidden />
                  <div className="min-w-0 flex-1 space-y-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <h2 className={`text-sm ${n.read_at ? "font-medium" : "font-semibold"}`}>{n.title}</h2>
                      {!n.read_at && <span className="rounded-full bg-brand-100 px-2 text-xs text-brand-800 dark:bg-brand-800 dark:text-brand-100">{t("notifications.new")}</span>}
                    </div>
                    <p className="whitespace-pre-line text-sm">{n.body}</p>
                    <p className="muted text-xs">{t(`notifications.kind.${n.kind}`)} · {formatDateTime(n.created_at, tz)}</p>
                    <div className="flex flex-wrap gap-1 pt-1">
                      {link && <Button variant="secondary" className="min-h-9 !px-3" onClick={() => open(n)}>{t("notifications.open")}</Button>}
                      {!n.read_at && <Button variant="ghost" className="min-h-9 !px-3" onClick={() => read.mutate(n.id)}>{t("notifications.markRead")}</Button>}
                      <Button variant="ghost" className="min-h-9 !px-3" onClick={() => del.mutate(n.id)} aria-label={t("notifications.delete", { title: n.title })}><Trash2 className="size-4" aria-hidden /><span className="sr-only sm:not-sr-only">{t("common.delete")}</span></Button>
                    </div>
                  </div>
                </Card>
              </li>);
          })}
        </ul>
      )}
      {(read.isError || del.isError || readAll.isError) && <ErrorBox error={read.error ?? del.error ?? readAll.error} />}
    </div>
  );
}
