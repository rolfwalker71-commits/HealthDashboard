import clsx from "clsx";
import { Activity, BarChart3, Bot, FileText, HeartPulse, LayoutDashboard, MoreHorizontal, Settings, Target, WifiOff } from "lucide-react";
import { Suspense, useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { NavLink, Outlet } from "react-router-dom";
import { useRegisterSW } from "virtual:pwa-register/react";
import { Button, Spinner } from "./ui";
import { NotificationBell } from "./notifications/NotificationBell";
import { ViewAsBar } from "./ViewAsBar";

const ITEMS = [
  { to: "/", key: "nav.dashboard", icon: LayoutDashboard, end: true },
  { to: "/gesundheit", key: "nav.health", icon: HeartPulse },
  { to: "/aktivitaeten", key: "nav.activities", icon: Activity },
  { to: "/analysen", key: "nav.analysis", icon: BarChart3 },
  { to: "/assistent", key: "nav.assistant", icon: Bot },
  { to: "/berichte", key: "nav.reports", icon: FileText },
  { to: "/ziele", key: "nav.goals", icon: Target },
  { to: "/einstellungen", key: "nav.settings", icon: Settings },
] as const;

function useOnline() {
  const [online, setOnline] = useState(navigator.onLine);
  useEffect(() => {
    const on = () => setOnline(true), off = () => setOnline(false);
    addEventListener("online", on); addEventListener("offline", off);
    return () => { removeEventListener("online", on); removeEventListener("offline", off); };
  }, []);
  return online;
}

export function Layout() {
  const { t } = useTranslation();
  const online = useOnline();
  const { needRefresh: [needRefresh], updateServiceWorker } = useRegisterSW();
  const linkCls = ({ isActive }: { isActive: boolean }) =>
    clsx("flex min-h-11 items-center gap-3 rounded-xl px-3 text-sm font-medium",
      isActive ? "bg-brand-700 text-white dark:bg-brand-600" : "hover:bg-black/5 dark:hover:bg-white/10");

  return (
    <div className="flex h-full flex-col md:flex-row">
      {/* Desktop/Tablet: Seitenleiste */}
      <aside className="surface safe-top hidden w-60 shrink-0 flex-col gap-1 border-y-0 border-l-0 p-3 md:flex">
        <div className="mb-3 flex items-center gap-2 px-2 text-lg font-semibold"><HeartPulse className="size-6 text-brand-600" aria-hidden /> <span className="flex-1">Health</span><NotificationBell /></div>
        <nav aria-label={t("nav.main")} className="flex flex-col gap-1">
          {ITEMS.map(({ to, key, icon: Icon, ...rest }) => (
            <NavLink key={to} to={to} className={linkCls} {...("end" in rest ? { end: true } : {})}><Icon className="size-5" aria-hidden />{t(key)}</NavLink>
          ))}
        </nav>
      </aside>

      <div className="flex min-h-0 flex-1 flex-col">
        {!online && (
          <div role="status" className="safe-top flex items-center justify-center gap-2 bg-amber-100 px-3 py-2 text-sm text-amber-900 dark:bg-amber-950 dark:text-amber-200">
            <WifiOff className="size-4" aria-hidden /> {t("common.offlineBanner")}
          </div>
        )}
        {needRefresh && (
          <div role="status" className="flex flex-wrap items-center justify-center gap-3 bg-brand-100 px-3 py-2 text-sm text-brand-800 dark:bg-brand-800 dark:text-brand-100">
            {t("common.updateAvailable")}
            <Button className="min-h-9 !px-3" onClick={() => void updateServiceWorker(true)}>{t("common.updateNow")}</Button>
          </div>
        )}
        <main className="safe-top min-h-0 flex-1 overflow-y-auto px-4 py-4 md:px-8 md:py-6">
          <div className="-mt-2 mb-1 flex justify-end md:hidden"><NotificationBell /></div>
          <div className="mx-auto max-w-6xl"><ViewAsBar /><Suspense fallback={<Spinner />}><Outlet /></Suspense></div>
        </main>

        {/* Smartphone: Tab-Leiste mit 4 Hauptbereichen + «Mehr» */}
        <nav aria-label={t("nav.main")} className="surface safe-bottom grid grid-cols-5 border-x-0 border-b-0 md:hidden">
          {[...ITEMS.slice(0, 4)].map(({ to, key, icon: Icon, ...rest }) => (
            <NavLink key={to} to={to} {...("end" in rest ? { end: true } : {})}
              className={({ isActive }) => clsx("flex min-h-14 flex-col items-center justify-center gap-0.5 text-[11px]", isActive ? "text-brand-700 dark:text-brand-300" : "muted")}>
              <Icon className="size-6" aria-hidden />{t(key)}
            </NavLink>
          ))}
          <NavLink to="/mehr" className={({ isActive }) => clsx("flex min-h-14 flex-col items-center justify-center gap-0.5 text-[11px]", isActive ? "text-brand-700 dark:text-brand-300" : "muted")}>
            <MoreHorizontal className="size-6" aria-hidden />{t("nav.more")}
          </NavLink>
        </nav>
      </div>
    </div>
  );
}

export function MorePage() {
  const { t } = useTranslation();
  return (
    <div className="space-y-2">
      <h1 className="mb-4 text-2xl font-semibold">{t("nav.more")}</h1>
      {ITEMS.slice(4).map(({ to, key, icon: Icon }) => (
        <NavLink key={to} to={to} className="surface flex min-h-14 items-center gap-3 rounded-2xl px-4"><Icon className="size-6 text-brand-600" aria-hidden />{t(key)}</NavLink>
      ))}
    </div>
  );
}
