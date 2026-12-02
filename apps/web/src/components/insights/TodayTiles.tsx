import { useQuery } from "@tanstack/react-query";
import { useMemo, type CSSProperties } from "react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router-dom";
import { DeltaChip } from "../DeltaChip";
import { MetricTile, useMetricItems } from "../MetricTile";
import { OriginBadge } from "../OriginBadge";
import { usePanels } from "../Panels";
import { Rings } from "../Rings";
import { Sparkline, useScrub } from "../Sparkline";
import { api } from "../../lib/api";
import { solidColor } from "../../lib/colors";
import { formatDay, formatNumber, isoDay } from "../../lib/format";
import { useTypesWithData } from "../../lib/queries";
import { BASELINE_DAYS, daysBetween, sparkStats } from "../../lib/spark";
import type { Ring, SleepOverview } from "../../lib/types";

const Q = "HKQuantityTypeIdentifier";
const STEPS = `${Q}StepCount`, WEIGHT = `${Q}BodyMass`;
const hm = (h: number) => `${Math.floor(h)}:${String(Math.round((h % 1) * 60)).padStart(2, "0")}`;
const back = (n: number) => { const d = new Date(); d.setDate(d.getDate() - n); return isoDay(d); };

/** Letzte Nacht mit den Nächten davor; Klick öffnet die Schlafseite. */
function SleepTile({ index }: { index: number }) {
  const { t } = useTranslation();
  const from = back(BASELINE_DAYS), to = back(0);
  const q = useQuery({ queryKey: ["sleep", "today-tile", from, to], queryFn: () => api<SleepOverview>(`/sleep/nights?from=${from}&to=${to}`), retry: false, staleTime: 5 * 60_000 });
  const model = useMemo(() => {
    const days = daysBetween(from, to), byDay = new Map((q.data?.nights ?? []).map((n) => [n.date, n.asleep_s / 3600]));
    const values = days.map((d) => byDay.get(d) ?? null);
    return { days, values, stats: sparkStats(values) };
  }, [q.data, from, to]);
  const s = useScrub(model.values);
  if (!q.data || model.stats.last === null) return null;
  const shown = s.idx !== null ? model.values[s.idx] : model.stats.last;
  const day = model.days[s.idx ?? model.stats.lastIdx];
  const fill = solidColor("sleep");
  return (
    <Link to="/gesundheit/schlaf" className="tile tile-pressable grid content-start gap-2" style={{ "--fill": fill, "--ring": fill } as CSSProperties}>
      <div className="flex items-start justify-between gap-2">
        <span className="text-[15px] font-bold leading-tight">{t("today.sleep")}</span>
        <DeltaChip pct={model.stats.pct} onColor />
      </div>
      <span className="stat-value text-6xl">{shown !== null ? hm(shown) : "–"}<span className="ml-1.5 text-sm font-semibold opacity-80">h:min</span></span>
      <div className="flex items-center justify-between gap-2"><span className="tile-muted text-xs font-semibold tabular-nums">{s.idx === null ? t("today.lastNight") : ""} {formatDay(day)}</span><OriginBadge origins={q.data.nights.find((n) => n.date === day)?.origins} /></div>
      <Sparkline values={model.values.slice(-14)} color="#fff" band={model.stats.band} bars height={48} idx={s.idx === null ? null : s.idx - (model.values.length - 14)}
        onFrac={(f) => s.set(f === null ? null : ((model.values.length - 14) + f * 13) / (model.values.length - 1))}
        delay={index * 0.04} label={t("health.spark", { name: t("today.sleep") })} />
    </Link>
  );
}

/** Aktivitätsringe des letzten Tages mit Daten. */
function RingsTile() {
  const { t } = useTranslation();
  const from = back(6), to = back(0);
  const q = useQuery({ queryKey: ["rings", "today-tile", from, to], queryFn: () => api<Ring[]>(`/activity/rings?from=${from}&to=${to}`), retry: false, staleTime: 5 * 60_000 });
  const r = [...(q.data ?? [])].reverse().find((x) => x.active_energy_kcal != null || x.exercise_min != null || x.stand_hours != null);
  if (!r) return null;
  const rows = [
    [t("rings.move"), r.active_energy_kcal, r.active_energy_goal, "kcal"],
    [t("rings.exercise"), r.exercise_min, r.exercise_goal, "min"],
    [t("rings.stand"), r.stand_hours, r.stand_goal, "h"],
  ] as const;
  return (
    <Link to="/aktivitaeten" className="tile tile-pressable grid content-start gap-3">
      <span className="text-[15px] font-bold leading-tight">{t("today.rings")}</span>
      <div className="flex items-center gap-4">
        <Rings ring={r} size={92} />
        <dl className="min-w-0 space-y-0.5 text-sm">
          {rows.map(([label, v, goal, unit]) => (
            <div key={label} className="flex items-baseline gap-2">
              <dt className="tile-muted w-16 shrink-0 text-xs font-semibold">{label}</dt>
              <dd className="font-bold tabular-nums">{v != null ? formatNumber(v, 0) : "–"}{goal ? <span className="tile-muted font-semibold"> / {formatNumber(goal, 0)}</span> : null}<span className="tile-muted text-xs font-semibold"> {unit}</span></dd>
            </div>
          ))}
        </dl>
      </div>
      <div className="flex items-center justify-between gap-2"><span className="tile-muted text-xs font-semibold tabular-nums">{formatDay(r.day)}</span><OriginBadge origins={["apple_health"]} /></div>
    </Link>
  );
}

/**
 * «Heute»: die Werte, die für den Tag zählen. Schritte (bisher), Schlaf der letzten Nacht, Gewicht (letzte Messung) und Ringe.
 * Fehlende Daten blenden die jeweilige Kachel aus; ohne jede Kachel verschwindet der Block.
 */
export function TodayTiles({ className = "" }: { className?: string }) {
  const { t } = useTranslation();
  const types = useTypesWithData();
  const { openMetric } = usePanels();
  const rows = useMemo(() => (types.data ?? []).filter((r) => r.type === STEPS || r.type === WEIGHT).map((r) => ({ type: r.type, count: r.count })), [types.data]);
  const { items } = useMetricItems(rows, "30d");
  const steps = items.find((i) => i.id === STEPS && i.values.some((v) => v !== null));
  const weight = items.find((i) => i.id === WEIGHT && i.values.some((v) => v !== null));
  return (
    <section aria-label={t("today.title")} className={`grid grid-cols-1 gap-3 sm:grid-cols-2 ${className}`}>
      <h2 className="sr-only">{t("today.title")}</h2>
      {steps && <MetricTile item={steps} index={0} onOpen={() => openMetric(steps.id)} showCount={false} height={48} />}
      <SleepTile index={1} />
      {weight && <MetricTile item={weight} index={2} onOpen={() => openMetric(weight.id)} showCount={false} height={48} />}
      <RingsTile />
    </section>
  );
}
