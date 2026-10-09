import { Bell } from "lucide-react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router-dom";
import { badgeText, useUnreadCount } from "../../lib/notifications";

/** Glocke mit Ungelesen-Zähler; führt zur Benachrichtigungszentrale. */
export function NotificationBell({ className = "" }: { className?: string }) {
  const { t } = useTranslation();
  const q = useUnreadCount();
  const count = q.data?.count ?? 0;
  return (
    <Link to="/benachrichtigungen" aria-label={count > 0 ? t("notifications.bellUnread", { count }) : t("notifications.bell")}
      className={`relative inline-flex size-11 items-center justify-center rounded-md hover:bg-black/5 dark:hover:bg-white/10 ${className}`}>
      <Bell className="size-5" aria-hidden />
      {count > 0 && (
        <span aria-hidden data-testid="unread-badge" className="absolute right-0.5 top-0.5 min-w-5 rounded-full bg-brand-700 px-1 text-center text-[11px] font-semibold leading-5 text-white dark:bg-brand-600">{badgeText(count)}</span>
      )}
    </Link>
  );
}
