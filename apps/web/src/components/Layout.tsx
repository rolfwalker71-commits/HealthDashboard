import clsx from "clsx";
import { Activity, BarChart3, Bot, FileText, HeartPulse, LayoutDashboard, MessageCircle, MoreHorizontal, Settings, Target, Users, WifiOff } from "lucide-react";
import { useQuery } from "@tanstack/react-query";
import { api } from "../lib/api";
import { Suspense, useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { NavLink, Outlet, useLocation } from "react-router-dom";
import { useRegisterSW } from "virtual:pwa-register/react";
import { Button, Spinner } from "./ui";
import { NotificationBell } from "./notifications/NotificationBell";
import { PlatformSwitch } from "./PlatformSwitch";
import { ViewAsBar } from "./ViewAsBar";
import { inkColor, toneColor, toneForPath } from "../lib/colors";
import { PanelProvider, usePanels } from "./Panels";
import { PanelHost } from "./PanelHost";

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

// Hier hätte der Schalter keine Wirkung: Diese Bereiche arbeiten immer mit allen Daten.
const UNFILTERED = /^\/(einstellungen|berichte|assistent|benachrichtigungen|mehr)/;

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

function CoachButton({ compact = false }: { compact?: boolean }) {
  const { t } = useTranslation();
  const { openCoach } = usePanels();
  const { pathname } = useLocation();
  return (
    <button type="button" onClick={() => openCoach({ screen: pathname === "/" ? "dashboard" : pathname.split("/")[1] || "dashboard" })}
      className="btn-grad inline-flex min-h-10 shrink-0 items-center gap-2 rounded-full px-4 text-sm font-semibold" aria-label={t("coach.open")}>
      <MessageCircle className="size-4" aria-hidden />{!compact && t("coach.name")}
    </button>
  );
}

export function Layout() {
  const { t } = useTranslation();
  const online = useOnline();
  const { needRefresh: [needRefresh], updateServiceWorker } = useRegisterSW();
  const { pathname } = useLocation();
  const items = useNavItems();
  const pill = ({ isActive }: { isActive: boolean }) =>
    clsx("flex min-h-10 shrink-0 items-center rounded-full px-4 text-sm font-semibold transition-colors",
      isActive ? "btn-grad" : "text-[var(--muted)] hover:bg-[var(--hover)] hover:text-[var(--text)]");

  return (
    <PanelProvider>
      <div className="flex h-full flex-col">
        {/* Desktop/Tablet: Kopfleiste mit Navigation als Pillen */}
        <header className="safe-top hidden shrink-0 items-center gap-6 px-8 py-4 md:flex">
          <NavLink to="/" className="flex shrink-0 items-baseline gap-2" aria-label="Health Analytics">
            <span className="font-[family-name:var(--font-num)] text-3xl font-black uppercase leading-none">Health</span>
            <span className="muted text-xs font-semibold">Analytics</span>
          </NavLink>
          <nav aria-label={t("nav.main")} className="flex min-w-0 flex-1 items-center gap-1 overflow-x-auto">
            {items.map(({ to, key, ...rest }) => (
              <NavLink key={to} to={to} className={pill} {...("end" in rest ? { end: true } : {})}>{t(key)}</NavLink>
            ))}
          </nav>
          <CoachButton />
          <NotificationBell />
        </header>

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
          <main className="safe-top min-h-0 flex-1 overflow-y-auto px-4 pb-6 pt-2 md:px-8" style={{ "--tone": inkColor(toneForPath(pathname)) } as React.CSSProperties}>
            <div className="mb-2 flex items-center justify-end gap-2 md:hidden"><CoachButton compact /><NotificationBell /></div>
            <div className="mx-auto max-w-[1500px]">{!UNFILTERED.test(pathname) && <PlatformSwitch />}<ViewAsBar /><Suspense fallback={<Spinner />}><Outlet /></Suspense></div>
          </main>

          {/* Smartphone: Tab-Leiste mit 4 Hauptbereichen + «Mehr» */}
          <nav aria-label={t("nav.main")} className="safe-bottom grid grid-cols-5 border-t md:hidden" style={{ background: "var(--surface)", borderColor: "var(--border)" }}>
            {[...items.slice(0, 4)].map(({ to, key, icon: Icon, tone, ...rest }) => (
              <NavLink key={to} to={to} {...("end" in rest ? { end: true } : {})} style={{ "--tone": toneColor(tone) } as React.CSSProperties}
                className={({ isActive }) => clsx("flex min-h-14 flex-col items-center justify-center gap-0.5 text-[11px] font-semibold", isActive ? "text-[var(--text)]" : "muted")}>
                <Icon className="size-6" aria-hidden />{t(key)}
              </NavLink>
            ))}
            <NavLink to="/mehr" className={({ isActive }) => clsx("flex min-h-14 flex-col items-center justify-center gap-0.5 text-[11px] font-semibold", isActive ? "text-[var(--text)]" : "muted")}>
              <MoreHorizontal className="size-6" aria-hidden />{t("nav.more")}
            </NavLink>
          </nav>
        </div>
      </div>
      <PanelHost />
    </PanelProvider>
  );
}

export function MorePage() {
  const { t } = useTranslation();
  const items = useNavItems();
  return (
    <div className="space-y-2">
      <h1 className="mb-4 font-[family-name:var(--font-num)] text-5xl font-black uppercase">{t("nav.more")}</h1>
      {items.slice(4).map(({ to, key, icon: Icon, tone }) => (
        <NavLink key={to} to={to} className="panel flex min-h-14 items-center gap-3 px-4 font-semibold"><Icon className="size-5" style={{ color: toneColor(tone) }} aria-hidden />{t(key)}</NavLink>
      ))}
    </div>
  );
}
