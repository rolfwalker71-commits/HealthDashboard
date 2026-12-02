import { inkColor } from "../lib/colors";
import { useQuery } from "@tanstack/react-query";
import clsx from "clsx";
import { useState } from "react";
import type { TFunction } from "i18next";
import { useTranslation } from "react-i18next";
import { Link, useNavigate } from "react-router-dom";
import { TrainingLoadPanel } from "../components/insights/TrainingLoadPanel";
import { OriginBadge } from "../components/OriginBadge";
import { Rings } from "../components/Rings";
import { Button, Card, Empty, ErrorBox, PageHeader, Segmented, Select, Spinner } from "../components/ui";
import { api } from "../lib/api";
import { useAuth } from "../lib/auth";
import { formatDateTime, formatDuration, formatNumber, formatDay, isoDay } from "../lib/format";
import { RANGES, rangeToDates, type RangeKey } from "../lib/range";
import { formatPace, sportIcon } from "../lib/sport";
import type { Ring, WorkoutSummary, WorkoutsSummaryData } from "../lib/types";

export const sportLabel = (t: TFunction, name: string): string => t(`sport.${name}`, { defaultValue: name });

export function ActivitiesPage() {
  const { t } = useTranslation();
  const { user } = useAuth();
  const nav = useNavigate();
  const [range, setRange] = useState<RangeKey>("90d");
  const [sport, setSport] = useState("");
  const [minKm, setMinKm] = useState("");
  const [picked, setPicked] = useState<string[]>([]);
  const { from, to } = rangeToDates(range);
  const qs = `from=${from ?? "1990-01-01"}&to=${to}${sport ? `&activity=${sport}` : ""}${minKm ? `&min_distance_km=${minKm}` : ""}`;
  const list = useQuery({ queryKey: ["workouts", qs], queryFn: () => api<WorkoutSummary[]>(`/workouts?${qs}&limit=300`) });
  const summary = useQuery({ queryKey: ["workouts", "summary", range], queryFn: () => api<WorkoutsSummaryData>(`/workouts/summary?group=none&from=${from ?? "1990-01-01"}&to=${to}`) });
  const rings = useQuery({ queryKey: ["rings"], queryFn: () => { const d = new Date(); const f = new Date(); f.setDate(d.getDate() - 6); return api<Ring[]>(`/activity/rings?from=${isoDay(f)}&to=${isoDay(d)}`); } });

  const sports = summary.data?.totals.map((x) => x.activity) ?? [];
  const toggle = (id: string) => setPicked((p) => (p.includes(id) ? p.filter((x) => x !== id) : p.length < 5 ? [...p, id] : p));
  const total = summary.data?.totals.reduce((a, x) => ({ count: a.count + x.count, distance: a.distance + x.distance_m, duration: a.duration + x.duration_s, energy: a.energy + x.energy_kcal }), { count: 0, distance: 0, duration: 0, energy: 0 });

  return (
    <div className="space-y-4">
      <PageHeader title={t("nav.activities")} actions={picked.length >= 2 ? <Button onClick={() => nav(`/aktivitaeten/vergleich?ids=${picked.join(",")}`)}>{t("workouts.compare", { count: picked.length })}</Button> : undefined} />
      <div className="flex flex-wrap items-end gap-3">
        <Segmented label={t("dashboard.range")} value={range} onChange={setRange} options={RANGES.map((r) => ({ value: r, label: t(`range.${r}`) }))} />
        <div className="w-48"><Select label={t("workouts.sport")} value={sport} onChange={(e) => setSport(e.target.value)}>
          <option value="">{t("workouts.allSports")}</option>{sports.map((s) => <option key={s} value={s}>{sportLabel(t, s)}</option>)}</Select></div>
        <label className="block space-y-1 text-sm"><span className="muted">{t("workouts.minKm")}</span>
          <input type="number" min={0} step={1} value={minKm} onChange={(e) => setMinKm(e.target.value)} className="min-h-10 w-28 rounded-md border bg-[var(--surface-2)] px-3 text-sm md:min-h-9" style={{ borderColor: "var(--border)" }} /></label>
      </div>

      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        {total && [["workouts.count", formatNumber(total.count, 0)], ["workouts.distance", `${formatNumber(total.distance / 1000, 1)} km`], ["workouts.duration", formatDuration(total.duration)], ["workouts.energy", total.energy ? `${formatNumber(total.energy, 0)} kcal` : "–"]].map(([k, v], i) => (
          <Card key={k} className="panel-tone" style={{ "--tone": [inkColor("mobility"), inkColor("activity"), inkColor("body"), inkColor("heart")][i] } as React.CSSProperties}><div className="muted text-xs">{t(k)}</div><div className="stat-value text-4xl text-[var(--tone,var(--accent))]">{v}</div></Card>))}
      </div>

      <TrainingLoadPanel />

      {(rings.data?.length ?? 0) > 0 && (
        <Card>
          <h2 className="mb-3 flex items-center gap-2 font-medium">{t("rings.title")}<OriginBadge origins={["apple_health"]} /></h2>
          <div className="flex gap-4 overflow-x-auto pb-1">
            {rings.data!.map((r) => (
              <figure key={r.day} className="flex shrink-0 flex-col items-center gap-1"><Rings ring={r} size={72} /><figcaption className="muted text-xs">{formatDay(r.day).slice(0, 5)}</figcaption></figure>))}
          </div>
        </Card>
      )}

      {list.isPending ? <Spinner /> : list.isError ? <ErrorBox error={list.error} /> : list.data.length === 0 ? <Empty>{t("workouts.none")}</Empty> : (
        <ul className="space-y-2">
          {list.data.map((w) => {
            const Icon = sportIcon(w.activity_name);
            const pace = w.distance_m && w.duration_s ? w.duration_s / (w.distance_m / 1000) : null;
            const on = picked.includes(w.id);
            return (
              <li key={w.id} className={clsx("surface flex items-center gap-3 rounded-lg p-3", on && "ring-2 ring-brand-600")}>
                <input type="checkbox" className="size-5" checked={on} onChange={() => toggle(w.id)} aria-label={t("workouts.select", { name: sportLabel(t, w.activity_name) })} />
                <Link to={`/aktivitaeten/${w.id}`} className="flex min-w-0 flex-1 items-center gap-3">
                  <Icon className="size-6 shrink-0 text-brand-600" aria-hidden />
                  <div className="min-w-0 flex-1">
                    <div className="font-medium">{sportLabel(t, w.activity_name)}{w.has_route && <span className="muted ml-2 text-xs">· {t("workouts.route")}</span>}</div>
                    <div className="muted flex items-center gap-2 text-xs">{formatDateTime(w.start_at, user?.timezone)}<OriginBadge origins={w.origins} /></div>
                  </div>
                  <div className="text-right text-sm">
                    {w.distance_m ? <div className="font-medium">{formatNumber(w.distance_m / 1000, 2)} km</div> : null}
                    <div className="muted text-xs">{formatDuration(w.duration_s)}{pace && w.activity_name !== "cycling" ? ` · ${formatPace(pace)}` : ""}{w.avg_hr ? ` · ${Math.round(w.avg_hr)} ♥` : ""}</div>
                  </div>
                </Link>
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}
