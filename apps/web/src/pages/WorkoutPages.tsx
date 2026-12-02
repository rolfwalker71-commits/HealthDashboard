import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { useTranslation } from "react-i18next";
import { Link, useParams, useSearchParams } from "react-router-dom";
import { Chart } from "../components/Chart";
import { OriginBadge } from "../components/OriginBadge";
import { RouteChart } from "../components/RouteCharts";
import { RouteMap } from "../components/RouteMap";
import { Button, Card, Empty, ErrorBox, PageHeader, Spinner } from "../components/ui";
import { api } from "../lib/api";
import { useAuth } from "../lib/auth";
import { formatDateTime, formatDuration, formatNumber } from "../lib/format";
import { formatPace } from "../lib/sport";
import type { CompareData, RouteData, WorkoutDetail } from "../lib/types";
import { sportLabel } from "./ActivitiesPage";

/** Kartenhöhe: rund 60 % der Fensterhöhe, zwischen 420 und 760 Pixeln. */
function useMapHeight() {
  const calc = () => Math.round(Math.min(760, Math.max(420, window.innerHeight * 0.6)));
  const [h, setH] = useState(calc);
  useEffect(() => { const on = () => setH(calc()); addEventListener("resize", on); return () => removeEventListener("resize", on); }, []);
  return h;
}


const ZONE_COLORS = ["#94a3b8", "#22c55e", "#eab308", "#f97316", "#ef4444"];

export function ZoneBars({ zones, ariaLabel }: { zones: WorkoutDetail["zones"]; ariaLabel: string }) {
  const total = zones.reduce((a, z) => a + z.seconds, 0);
  if (total === 0) return null;
  return (
    <div role="img" aria-label={ariaLabel} className="space-y-1.5">
      {zones.map((z) => (
        <div key={z.zone} className="flex items-center gap-2 text-xs">
          <span className="w-8 shrink-0 font-medium">{z.label}</span>
          <div className="h-3 flex-1 overflow-hidden rounded-full bg-black/5 dark:bg-white/10"><div className="h-full rounded-full" style={{ width: `${(z.seconds / total) * 100}%`, background: ZONE_COLORS[z.zone - 1] }} /></div>
          <span className="muted w-28 shrink-0 text-right">{formatDuration(z.seconds)} · {z.from_bpm}{z.to_bpm ? `–${z.to_bpm}` : "+"}</span>
        </div>))}
    </div>
  );
}

export function WorkoutDetailPage() {
  const { t } = useTranslation();
  const mapHeight = useMapHeight();
  const { id = "" } = useParams();
  const { user } = useAuth();
  const qc = useQueryClient();
  const w = useQuery({ queryKey: ["workout", id], queryFn: () => api<WorkoutDetail>(`/workouts/${id}`) });
  const route = useQuery({ queryKey: ["workout", id, "route"], queryFn: () => api<RouteData>(`/workouts/${id}/route`), enabled: !!w.data?.has_route });
  const [cursor, setCursor] = useState<number | null>(null);
  const [maxHr, setMaxHr] = useState<string>("");
  const savePref = useMutation({ mutationFn: () => api("/me/preferences", { method: "PUT", body: { max_hr: Number(maxHr) } }), onSuccess: () => qc.invalidateQueries({ queryKey: ["workout", id] }) });

  if (w.isPending) return <Spinner />;
  if (w.isError) return <ErrorBox error={w.error} />;
  const d = w.data;
  const pace = d.distance_m ? d.duration_s / (d.distance_m / 1000) : null;
  const stats: [string, string][] = [
    [t("workouts.distance"), d.distance_m ? `${formatNumber(d.distance_m / 1000, 2)} km` : "–"],
    [t("workouts.duration"), formatDuration(d.duration_s)],
    [t("workouts.pace"), pace ? formatPace(pace) : "–"],
    [t("workouts.energy"), d.energy_kcal ? `${formatNumber(d.energy_kcal, 0)} kcal` : "–"],
    [t("workouts.ascent"), d.elevation_gain_m != null ? `${formatNumber(d.elevation_gain_m, 0)} m` : route.data ? `${formatNumber(route.data.ascent_m, 0)} m` : "–"],
    [t("workouts.avgHr"), d.avg_hr ? `${Math.round(d.avg_hr)} /min` : "–"],
    [t("workouts.maxHr"), d.max_hr ? `${Math.round(d.max_hr)} /min` : "–"],
  ];
  return (
    <div className="space-y-4">
      <Link to="/aktivitaeten" className="muted inline-flex min-h-9 items-center gap-1 text-sm"><ArrowLeft className="size-4" aria-hidden />{t("nav.activities")}</Link>
      <PageHeader title={sportLabel(t, d.activity_name)} />
      <p className="muted -mt-3 text-sm">{formatDateTime(d.start_at, user?.timezone)} – {formatDateTime(d.end_at, user?.timezone).slice(11)}{d.source_name ? ` · ${d.source_name}` : ""} <OriginBadge origins={d.origins} full className="ml-1 align-middle" /></p>
      <dl className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        {stats.map(([k, v]) => <Card key={k} className="panel-tone"><dt className="muted text-xs">{k}</dt><dd className="stat-value mt-1 text-4xl text-[var(--tone,var(--accent))]">{v}</dd></Card>)}
      </dl>
      {d.has_route && (
        <Card className="space-y-3">
          <h2 className="font-medium">{t("workouts.routeTitle")}</h2>
          {route.isPending ? <Spinner /> : route.isError ? <ErrorBox error={route.error} /> : (
            <>
              <RouteMap route={route.data} cursor={cursor} height={mapHeight} />
              <RouteChart route={route.data} metric="alt" onHover={setCursor} />
              <RouteChart route={route.data} metric="speed" onHover={setCursor} />
              {route.data.profile.some((p) => p.hr != null) ? <RouteChart route={route.data} metric="hr" onHover={setCursor} /> : <p className="muted text-sm">{t("workouts.noHrAlong")}</p>}
              {route.data.splits.length > 0 && (
                <table className="w-full text-sm"><caption className="muted mb-1 text-left text-xs">{t("workouts.splits")}</caption>
                  <thead><tr className="muted text-left text-xs"><th>km</th><th>{t("workouts.pace")}</th><th>{t("workouts.avgHr")}</th></tr></thead>
                  <tbody>{route.data.splits.map((s) => <tr key={s.km}><td>{s.km}</td><td>{formatPace(s.pace_s_per_km)}</td><td>{s.avg_hr ? Math.round(s.avg_hr) : "–"}</td></tr>)}</tbody></table>)}
            </>)}
        </Card>
      )}
      <Card className="space-y-3">
        <h2 className="font-medium">{t("workouts.zones")}</h2>
        {d.zones.some((z) => z.seconds > 0) ? <ZoneBars zones={d.zones} ariaLabel={t("workouts.zones")} /> : <p className="muted text-sm">{t("workouts.noZones")}</p>}
        <form className="flex flex-wrap items-end gap-2" onSubmit={(e) => { e.preventDefault(); savePref.mutate(); }}>
          <label className="block space-y-1 text-sm"><span className="muted">{t("workouts.maxHrSetting")}</span>
            <input type="number" min={100} max={240} value={maxHr} placeholder={String(d.max_hr_setting)} onChange={(e) => setMaxHr(e.target.value)} className="min-h-11 w-28 rounded-md border bg-[var(--surface)] px-3" style={{ borderColor: "var(--border)" }} /></label>
          <Button type="submit" variant="secondary" disabled={!maxHr || savePref.isPending}>{t("common.save")}</Button>
        </form>
        <p className="muted text-xs">{t("workouts.zoneNote")}</p>
      </Card>
    </div>
  );
}

export function ComparePage() {
  const { t } = useTranslation();
  const [params] = useSearchParams();
  const ids = params.get("ids") ?? "";
  const q = useQuery({ queryKey: ["compare", ids], queryFn: () => api<CompareData>(`/workouts/compare?ids=${ids}`), enabled: ids.split(",").length >= 2 });
  const pacesOption = useMemo(() => {
    if (!q.data) return null;
    return {
      legend: { top: 0, textStyle: { color: "#93a3b8" } },
      tooltip: { trigger: "axis", valueFormatter: (v: number | null) => (v == null ? "–" : formatPace(Number(v))) },
      xAxis: { type: "category", name: "km", data: Array.from({ length: Math.max(0, ...q.data.items.map((i) => i.splits.length)) }, (_, i) => i + 1) },
      yAxis: { type: "value", inverse: true, scale: true, axisLabel: { formatter: (v: number) => formatPace(v).replace("/km", "") } },
      series: q.data.items.map((i) => ({ type: "line", name: `${sportLabel(t, i.workout.activity_name)} ${formatDateTime(i.workout.start_at).slice(0, 10)}`, data: i.splits.map((s) => s.pace_s_per_km) })),
    };
  }, [q.data, t]);
  if (ids.split(",").length < 2) return <Empty>{t("workouts.pickTwo")}</Empty>;
  if (q.isPending) return <Spinner />;
  if (q.isError) return <ErrorBox error={q.error} />;
  return (
    <div className="space-y-4">
      <Link to="/aktivitaeten" className="muted inline-flex min-h-9 items-center gap-1 text-sm"><ArrowLeft className="size-4" aria-hidden />{t("nav.activities")}</Link>
      <PageHeader title={t("workouts.compareTitle")} />
      <div className="overflow-x-auto"><table className="w-full min-w-[32rem] text-sm">
        <thead><tr className="muted text-left text-xs"><th /> {q.data.items.map((i) => <th key={i.workout.id} className="p-2">{sportLabel(t, i.workout.activity_name)}<br />{formatDateTime(i.workout.start_at).slice(0, 10)}</th>)}</tr></thead>
        <tbody>
          {([
            ["workouts.distance", (i) => (i.workout.distance_m ? `${formatNumber(i.workout.distance_m / 1000, 2)} km` : "–")],
            ["workouts.duration", (i) => formatDuration(i.workout.duration_s)],
            ["workouts.pace", (i) => formatPace(i.pace_s_per_km)],
            ["workouts.speed", (i) => (i.avg_speed_kmh ? `${formatNumber(i.avg_speed_kmh, 1)} km/h` : "–")],
            ["workouts.energy", (i) => (i.workout.energy_kcal ? `${formatNumber(i.workout.energy_kcal, 0)} kcal` : "–")],
            ["workouts.avgHr", (i) => (i.workout.avg_hr ? `${Math.round(i.workout.avg_hr)}` : "–")],
          ] as [string, (i: CompareData["items"][number]) => string][]).map(([k, f]) => (
            <tr key={k} className="border-t" style={{ borderColor: "var(--border)" }}><th className="muted p-2 text-left font-normal">{t(k)}</th>{q.data.items.map((i) => <td key={i.workout.id} className="p-2 font-medium">{f(i)}</td>)}</tr>))}
        </tbody></table></div>
      {pacesOption && q.data.items.some((i) => i.splits.length) && <Card><h2 className="mb-2 font-medium">{t("workouts.paceBySplit")}</h2><Chart option={pacesOption} height={260} ariaLabel={t("workouts.paceBySplit")} /></Card>}
      <Card className="space-y-4"><h2 className="font-medium">{t("workouts.zones")}</h2>
        {q.data.items.map((i) => <div key={i.workout.id}><div className="mb-1 text-xs font-medium">{sportLabel(t, i.workout.activity_name)} · {formatDateTime(i.workout.start_at).slice(0, 10)}</div><ZoneBars zones={i.zones} ariaLabel={t("workouts.zones")} /></div>)}</Card>
    </div>
  );
}
