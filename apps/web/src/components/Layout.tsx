import clsx from "clsx";
import { Activity, BarChart3, Bot, FileText, HeartPulse, LayoutDashboard, MoreHorizontal, Settings, Target, Users, WifiOff } from "lucide-react";
import { useQuery } from "@tanstack/react-query";
import { api } from "../lib/api";
import { Suspense, useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { NavLink, Outlet, useLocation } from "react-router-dom";
import { useRegisterSW } from "virtual:pwa-register/react";
import { Button, Spinner } from "./ui";
import { NotificationBell } from "./notifications/NotificationBell";
import { ViewAsBar } from "./ViewAsBar";
import { toneColor, toneForPath } from "../lib/colors";

const ITEMS = [
  { to: "/", key: "nav.dashboard", icon: LayoutDashboard, tone: "accent", end: true },
  { to: "/gesundheit", key: "nav.health", icon: HeartPulse, tone: "heart" },
  { to: "/aktivitaeten", key: "nav.activities", icon: Activity, tone: "activity" },
  { to: "/analysen", key: "nav.analysis", icon: BarChart3, tone: "analysis" },
  { to: "/assistent", key: "nav.assistant", icon: Bot, tone: "assistant" },
  { to: "/berichte", key: "nav.reports", icon: FileText, tone: "reports" },
  { to: "/ziele", key: "nav.goals", icon: Target, tone: "goals" },
  { to: "/einstellungen", key: "nav.settings", icon: Settings, tone: "settings" },
] as const;

const FAMILY = { to: "/familie", key: "nav.family", icon: Users, tone: "family" } as const;

/** Hauptnavigation; «Familie» erscheint nur, wenn jemand Daten mit mir teilt. */
function useNavItems() {
  const q = useQuery({ queryKey: ["sharing", "with-me"], queryFn: () => api<unknown[]>("/sharing/shared-with-me"), retry: false });
  const items = [...ITEMS];
  if ((q.data?.length ?? 0) > 0) items.splice(items.length - 1, 0, FAMILY as unknown as (typeof ITEMS)[number]);
  return items;
}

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
  const { pathname } = useLocation();
  const items = useNavItems();
  const current = items.find((i) => (i.to === "/" ? pathname === "/" : pathname.startsWith(i.to)));
  const linkCls = ({ isActive }: { isActive: boolean }) =>
    clsx("relative flex min-h-9 items-center gap-3 rounded-md px-3 text-[13px] font-medium transition-colors",
      isActive ? "bg-[color-mix(in_srgb,var(--tone)_14%,transparent)] text-[var(--text)] before:absolute before:inset-y-1.5 before:left-0 before:w-[3px] before:rounded-full before:bg-[var(--tone)]"
        : "text-[var(--muted)] hover:bg-[var(--hover)] hover:text-[var(--text)]");

  return (
    <div className="flex h-full flex-col md:flex-row">
      {/* Desktop/Tablet: Seitenleiste */}
      <aside className="surface safe-top hidden w-56 shrink-0 flex-col gap-1 border-y-0 border-l-0 p-3 md:flex">
        <div className="mb-4 flex items-center gap-2.5 px-2 pt-1">
          <span className="grid size-8 place-items-center rounded-lg text-white shadow-sm" style={{ background: "linear-gradient(135deg,#ff6b81,#b3123f)" }}><HeartPulse className="size-4.5" aria-hidden /></span>
          <span className="leading-tight"><span className="block text-[15px] font-semibold">Health</span><span className="muted block text-[11px]">Analytics</span></span>
        </div>
        <nav aria-label={t("nav.main")} className="flex flex-col gap-0.5">
          {items.map(({ to, key, icon: Icon, tone, ...rest }) => (
            <NavLink key={to} to={to} className={linkCls} style={{ "--tone": toneColor(tone) } as React.CSSProperties} {...("end" in rest ? { end: true } : {})}><Icon className="size-5" style={{ color: toneColor(tone) }} aria-hidden />{t(key)}</NavLink>
          ))}
        </nav>
      </aside>

      <div className="flex min-h-0 min-w-0 flex-1 flex-col">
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
        <header className="surface hidden h-12 shrink-0 items-center justify-between border-x-0 border-t-0 px-6 md:flex">
          <div className="flex items-center gap-2 text-[13px]"><span className="muted">Health</span><span className="muted">/</span><span className="font-medium" style={{ color: toneColor(current?.tone) }}>{current ? t(current.key) : ""}</span></div>
          <NotificationBell />
        </header>
        <main className="tone-glow safe-top min-h-0 flex-1 overflow-y-auto px-4 py-4 md:px-6 md:py-5" style={{ "--tone": toneColor(toneForPath(pathname)) } as React.CSSProperties}>
          <div className="mb-1 flex justify-end md:hidden"><NotificationBell /></div>
          <div className="mx-auto max-w-[1500px]"><ViewAsBar /><Suspense fallback={<Spinner />}><Outlet /></Suspense></div>
        </main>

        {/* Smartphone: Tab-Leiste mit 4 Hauptbereichen + «Mehr» */}
        <nav aria-label={t("nav.main")} className="surface safe-bottom grid grid-cols-5 border-x-0 border-b-0 md:hidden">
          {[...items.slice(0, 4)].map(({ to, key, icon: Icon, tone, ...rest }) => (
            <NavLink key={to} to={to} {...("end" in rest ? { end: true } : {})} style={{ "--tone": toneColor(tone) } as React.CSSProperties}
              className={({ isActive }) => clsx("flex min-h-14 flex-col items-center justify-center gap-0.5 text-[11px]", isActive ? "text-[var(--tone)]" : "muted")}>
              <Icon className="size-6" aria-hidden />{t(key)}
            </NavLink>
          ))}
          <NavLink to="/mehr" className={({ isActive }) => clsx("flex min-h-14 flex-col items-center justify-center gap-0.5 text-[11px]", isActive ? "text-[var(--tone,var(--accent))]" : "muted")}>
            <MoreHorizontal className="size-6" aria-hidden />{t("nav.more")}
          </NavLink>
        </nav>
      </div>
    </div>
  );
}

export function MorePage() {
  const { t } = useTranslation();
  const items = useNavItems();
  return (
    <div className="space-y-2">
      <h1 className="mb-4 text-2xl font-semibold">{t("nav.more")}</h1>
      {items.slice(4).map(({ to, key, icon: Icon, tone }) => (
        <NavLink key={to} to={to} className="panel flex min-h-14 items-center gap-3 px-4"><Icon className="size-5" style={{ color: toneColor(tone) }} aria-hidden />{t(key)}</NavLink>
      ))}
    </div>
  );
}
