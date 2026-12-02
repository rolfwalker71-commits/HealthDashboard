import { useEffect } from "react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { OriginBadge, TypeOrigins } from "./OriginBadge";
import { Rings } from "./Rings";
import { api } from "../lib/api";
import { formatDate, formatDay, formatDuration, formatNumber, isoDay } from "../lib/format";
import { formatPace, sportIcon } from "../lib/sport";
import type { Ring, SleepOverview, WorkoutSummary } from "../lib/types";
import { MetricChart } from "./MetricChart";
import { Chart } from "./Chart";
import { solidColor, toneColor } from "../lib/colors";
import { usePanels } from "./Panels";
import { toneOfType } from "../lib/spark";
import { changePct, previousPeriod, useAnnotations } from "../lib/insights";
import { ArrowDown, ArrowUp } from "lucide-react";
import { GoalWidget } from "./reports/GoalWidget";
import { Card, Empty, ErrorBox, SkeletonBlock } from "./ui";
import { defaultStat, formatValue, type Stat } from "../lib/catalog";
import { formatDateTime } from "../lib/format";
import { loadOffline, saveOffline } from "../lib/offline";
import { defaultBucket, rangeToDates, type Bucket, type RangeKey } from "../lib/range";
import { useCatalogMap, useLatest, useSeries } from "../lib/queries";
import type { Series, Widget } from "../lib/types";

export const WIDGET_KINDS: Widget["kind"][] = ["bar", "trend", "number", "activity_rings", "sleep", "workouts", "goal"];
export const NEEDS_METRIC = (k: Widget["kind"]) => k === "bar" || k === "trend" || k === "number";

export function widgetTitle(w: Widget, name: (id: string) => string): string {
  if (!w.title && w.kind === "activity_rings") return "Aktivitätsringe";
  if (!w.title && w.kind === "sleep") return "Schlaf";
  if (!w.title && w.kind === "workouts") return "Workouts";
  if (!w.title && w.kind === "goal") return "Ziel";
  return w.title || (typeof w.config.type === "string" ? name(w.config.type) : w.kind);
}

export function WidgetCard({ widget, timeZone, rangeOverride = null, compare = false }: { widget: Widget; timeZone: string; rangeOverride?: RangeKey | null; compare?: boolean }) {
  const { t } = useTranslation();
  const { map, name } = useCatalogMap();
  const type = String(widget.config.type ?? "");
  const spec = map.get(type);
  const stat = (widget.config.stat as Stat | undefined) ?? defaultStat(spec);
  const range = rangeOverride ?? (widget.config.range as RangeKey | undefined) ?? "30d";
  const bucket = (rangeOverride ? undefined : (widget.config.bucket as Bucket | undefined)) ?? defaultBucket(range);
  const title = widget.kind === "goal" && !widget.title ? t("widget.kind.goal") : widgetTitle(widget, name);
  const toneKey = widget.kind === "sleep" ? "sleep" : widget.kind === "goal" ? "goals" : widget.kind === "activity_rings" || widget.kind === "workouts" ? "activity" : toneOfType(type, spec?.group);
  const solid = widget.kind === "number" || widget.kind === "trend" || widget.kind === "bar" || widget.kind === "sleep";
  const tone = solid ? "#ffffff" : toneColor(toneKey);
  const { openMetric } = usePanels();
  const link = "panel-link shrink-0";

  const head = (
    <div className="flex items-start justify-between gap-2">
      <h2 className={`panel-title truncate ${solid ? "!text-white" : ""}`}>{title}</h2>
      <span className="mr-auto">
        {type && <TypeOrigins types={[type]} />}
        {widget.kind === "sleep" && <TypeOrigins types={["HKCategoryTypeIdentifierSleepAnalysis"]} />}
        {widget.kind === "activity_rings" && <OriginBadge origins={["apple_health"]} />}
      </span>
      {widget.kind === "workouts" && <Link to="/aktivitaeten" className={link}>{t("common.details")}</Link>}
      {widget.kind === "sleep" && <Link to="/gesundheit/schlaf" className={link}>{t("common.details")}</Link>}
      {type && <button type="button" onClick={() => openMetric(type)} className={link}>{t("common.details")}</button>}
    </div>
  );
  const body = (
    <>
      {widget.kind === "number" && stat === "latest" ? <LatestBody type={type} timeZone={timeZone} tone={tone} /> : null}
      {widget.kind === "number" && stat !== "latest" ? <StatBody type={type} stat={stat} range={range} tone={tone} compare={compare} /> : null}
      {(widget.kind === "trend" || widget.kind === "bar") && (
        <SeriesBody type={type} kind={widget.kind === "bar" ? "bar" : "line"} stat={stat === "latest" ? "avg" : stat} range={range} bucket={bucket} height={widget.height * 150} tone={tone} compare={compare} />
      )}
      {widget.kind === "activity_rings" && <RingsBody />}
      {widget.kind === "sleep" && <SleepBody />}
      {widget.kind === "workouts" && <WorkoutsBody timeZone={timeZone} />}
      {widget.kind === "goal" && <GoalWidget goalId={String(widget.config.goal_id ?? "")} />}
      {!["number", "trend", "bar", "activity_rings", "sleep", "workouts", "goal"].includes(widget.kind) && <Empty>{t("widget.unavailable")}</Empty>}
    </>
  );
  return solid ? (
    <div className="tile flex h-full min-h-36 flex-col gap-2" style={{ "--fill": solidColor(toneKey) } as React.CSSProperties}>{head}{body}</div>
  ) : (
    <Card className="flex h-full min-h-36 flex-col gap-2 !p-4" style={{ "--tone": tone } as React.CSSProperties}>{head}{body}</Card>
  );
}

function LatestBody({ type, timeZone, tone }: { type: string; timeZone: string; tone: string }) {
  const { t } = useTranslation();
  const { map } = useCatalogMap();
  const q = useLatest([type]);
  const spec = map.get(type);
  const row = q.data?.[0];
  useEffect(() => { if (row) saveOffline(`latest:${type}`, row); }, [row, type]);
  if (q.isPending) return <SkeletonBlock />;
  if (q.isError) {
    const off = loadOffline<typeof row>(`latest:${type}`);
    if (off?.value) return <BigNumber value={formatValue(spec, type, off.value.value)} sub={t("widget.offlineStand", { date: formatDateTime(off.at, timeZone) })} />;
    return <ErrorBox error={q.error} />;
  }
  if (!row) return <Empty>{t("common.noData")}</Empty>;
  return <BigNumber value={formatValue(spec, type, row.value)} sub={formatDateTime(row.at, timeZone)} spark={<Spark type={type} color={tone} />} />;
}

function statValue(pts: Series["points"], stat: Stat): number | null {
  if (!pts.length) return null;
  const n = pts.reduce((a, p) => a + p.count, 0);
  return stat === "sum" ? pts.reduce((a, p) => a + (p.sum ?? 0), 0) : stat === "min" ? Math.min(...pts.map((p) => p.min ?? Infinity)) : stat === "max" ? Math.max(...pts.map((p) => p.max ?? -Infinity)) : (pts.reduce((a, p) => a + (p.avg ?? 0) * p.count, 0) / (n || 1));
}

function Chip({ pct, label }: { pct: number | null; label: string }) {
  if (pct === null) return null;
  const Icon = pct >= 0 ? ArrowUp : ArrowDown;
  return <span className="muted inline-flex items-center gap-0.5 text-xs"><Icon className="size-3" aria-hidden />{label}</span>;
}

function StatBody({ type, stat, range, tone, compare }: { type: string; stat: Stat; range: RangeKey; tone: string; compare: boolean }) {
  const { t } = useTranslation();
  const { map } = useCatalogMap();
  const { from, to } = rangeToDates(range);
  const prev = from ? previousPeriod(from, to) : null;
  const q = useSeries(type, from, to, "year");
  const pq = useSeries(compare && prev ? type : "", prev?.from, prev?.to, "year");
  if (q.isPending) return <SkeletonBlock />;
  if (q.isError) return <ErrorBox error={q.error} />;
  const pts = q.data.points;
  if (!pts.length) return <Empty>{t("common.noData")}</Empty>;
  const value = statValue(pts, stat) as number;
  const pct = compare ? changePct(value, statValue(pq.data?.points ?? [], stat)) : null;
  return <BigNumber value={formatValue(map.get(type), type, value)} sub={t(`range.${range}`)} chip={compare ? <Chip pct={pct} label={pct === null ? "" : t("week.vsPrev", { pct: `${pct > 0 ? "+" : ""}${formatNumber(pct, 0)} %` })} /> : undefined} spark={<Spark type={type} color={tone} />} />;
}

function SeriesBody({ type, kind, stat, range, bucket, height, tone, compare }: { type: string; kind: "line" | "bar"; stat: Stat; range: RangeKey; bucket: Bucket; height: number; tone: string; compare: boolean }) {
  const { t } = useTranslation();
  const { map } = useCatalogMap();
  const { from, to } = rangeToDates(range);
  const q = useSeries(type, from, to, bucket);
  const prev = compare && from ? previousPeriod(from, to) : null;
  const pq = useSeries(prev ? type : "", prev?.from, prev?.to, bucket);
  const ann = useAnnotations(from, to);
  const key = `series:${type}:${range}:${bucket}`;
  useEffect(() => { if (q.data) saveOffline(key, q.data); }, [q.data, key]);
  if (q.isPending) return <SkeletonBlock />;
  let data: Series | undefined = q.data;
  let stale: string | null = null;
  if (q.isError) {
    const off = loadOffline<Series>(key);
    if (!off) return <ErrorBox error={q.error} />;
    data = off.value; stale = off.at;
  }
  if (!data || !data.points.length) return <Empty>{t("common.noData")}</Empty>;
  return (
    <div className="min-h-0 flex-1">
      <MetricChart series={data} type={map.get(type)} stat={stat} kind={kind} height={Math.max(height, 150)} color={tone} onColor={tone === "#ffffff"} compare={prev ? pq.data : undefined} compareShiftDays={prev?.shiftDays ?? 0} annotations={ann.data} />
      {stale && <p className="muted text-xs">{t("widget.offlineStand", { date: formatDateTime(stale) })}</p>}
    </div>
  );
}

function BigNumber({ value, sub, spark, chip }: { value: string; sub?: string; spark?: React.ReactNode; chip?: React.ReactNode }) {
  return (
    <div className="mt-auto flex flex-col gap-1">
      <div className="stat-value text-6xl">{value}</div>
      {sub && <div className="muted text-xs">{sub}</div>}
      {chip}
      {spark}
    </div>
  );
}

/** Kleiner Verlauf der letzten 30 Tage unter der Kennzahl (wie ein «Stat»-Panel). Fehler und leere Reihen bleiben unsichtbar. */
function Spark({ type, color }: { type: string; color: string }) {
  const { t } = useTranslation();
  const { from, to } = rangeToDates("30d");
  const q = useSeries(type, from, to, "day");
  const pts = q.data?.points.map((p) => [p.bucket, p.avg ?? p.sum] as [string, number | null]).filter((p) => p[1] !== null) ?? [];
  if (pts.length < 2) return null;
  const rest = pts.slice(0, -1).map((p) => p[1] as number);
  const pct = changePct(pts[pts.length - 1][1] as number, rest.reduce((a, b) => a + b, 0) / rest.length);
  const option = {
    grid: { left: 0, right: 0, top: 2, bottom: 0, containLabel: false },
    tooltip: { show: false },
    xAxis: { type: "time", show: false },
    yAxis: { type: "value", show: false, scale: true },
    series: [{ type: "line", data: pts, showSymbol: false, silent: true, smooth: 0.35, smoothMonotone: "x", lineStyle: { width: 1.5, color },
      areaStyle: { color: { type: "linear", x: 0, y: 0, x2: 0, y2: 1, colorStops: [{ offset: 0, color: `${color}44` }, { offset: 1, color: `${color}00` }] } } }],
  };
  return (
    <>
      <Chip pct={pct} label={pct === null ? "" : t("cmp.vs30", { pct: `${pct > 0 ? "+" : ""}${formatNumber(pct, 0)} %` })} />
      <div aria-hidden className="-mx-1 mt-1"><Chart option={option} height={44} ariaLabel="" /></div>
    </>
  );
}

function RingsBody() {
  const { t } = useTranslation();
  const q = useQuery({ queryKey: ["rings", "latest"], queryFn: () => { const d = new Date(), f = new Date(); f.setDate(d.getDate() - 6); return api<Ring[]>(`/activity/rings?from=${isoDay(f)}&to=${isoDay(d)}`); } });
  if (q.isPending) return <SkeletonBlock />;
  if (q.isError) return <ErrorBox error={q.error} />;
  const r = q.data.at(-1);
  if (!r) return <Empty>{t("common.noData")}</Empty>;
  return (
    <div className="flex items-center gap-4"><Rings ring={r} size={104} />
      <div className="text-sm"><div className="font-medium">{formatDay(r.day)}</div>
        <div className="muted">{t("rings.move")}: {r.active_energy_kcal != null ? formatNumber(r.active_energy_kcal, 0) : "–"}{r.active_energy_goal ? ` / ${formatNumber(r.active_energy_goal, 0)}` : ""} kcal</div>
        <div className="muted">{t("rings.exercise")}: {r.exercise_min != null ? formatNumber(r.exercise_min, 0) : "–"}{r.exercise_goal ? ` / ${formatNumber(r.exercise_goal, 0)}` : ""} min</div>
        <div className="muted">{t("rings.stand")}: {r.stand_hours != null ? formatNumber(r.stand_hours, 0) : "–"}{r.stand_goal ? ` / ${formatNumber(r.stand_goal, 0)}` : ""} h</div></div></div>
  );
}

function SleepBody() {
  const { t } = useTranslation();
  const q = useQuery({ queryKey: ["sleep", "latest"], queryFn: () => { const d = new Date(), f = new Date(); f.setDate(d.getDate() - 6); return api<SleepOverview>(`/sleep/nights?from=${isoDay(f)}&to=${isoDay(d)}`); } });
  if (q.isPending) return <SkeletonBlock />;
  if (q.isError) return <ErrorBox error={q.error} />;
  const n = q.data.nights.at(-1);
  if (!n) return <Empty>{t("common.noData")}</Empty>;
  const total = n.deep_s + n.core_s + n.rem_s + n.unspecified_s + n.awake_s || 1;
  const seg = (v: number, c: string) => <div style={{ width: `${(v / total) * 100}%`, background: c }} />;
  return (
    <div className="mt-auto space-y-2">
      <div className="stat-value text-6xl">{formatDuration(n.asleep_s)}</div>
      <div className="flex h-2 gap-0.5 overflow-hidden rounded-full">{seg(n.deep_s, "#ffffff")}{seg(n.core_s, "rgba(255,255,255,.72)")}{seg(n.rem_s, "rgba(255,255,255,.5)")}{seg(n.unspecified_s, "rgba(255,255,255,.3)")}{seg(n.awake_s, "#ffd166")}</div>
      <div className="muted text-xs">{formatDate(`${n.date}T12:00:00`)}{n.efficiency ? ` · ${t("sleep.eff", { v: formatNumber(n.efficiency * 100, 0) })}` : ""}</div>
    </div>
  );
}

function WorkoutsBody({ timeZone }: { timeZone: string }) {
  const { t } = useTranslation();
  const q = useQuery({ queryKey: ["workouts", "latest"], queryFn: () => api<WorkoutSummary[]>("/workouts?limit=5") });
  if (q.isPending) return <SkeletonBlock />;
  if (q.isError) return <ErrorBox error={q.error} />;
  if (!q.data.length) return <Empty>{t("common.noData")}</Empty>;
  return (
    <ul className="space-y-2 text-sm">{q.data.map((w) => { const I = sportIcon(w.activity_name); return (
      <li key={w.id}><Link to={`/aktivitaeten/${w.id}`} className="flex items-center gap-2"><I className="size-4 text-brand-600" aria-hidden />
        <span className="flex-1 truncate">{t(`sport.${w.activity_name}`, { defaultValue: w.activity_name })}</span>
        <OriginBadge origins={w.origins} />
        <span className="muted text-xs">{w.distance_m ? `${formatNumber(w.distance_m / 1000, 1)} km` : formatDuration(w.duration_s)}{w.distance_m && w.activity_name === "running" ? ` · ${formatPace(w.duration_s / (w.distance_m / 1000))}` : ""} · {formatDay(new Date(w.start_at).toLocaleDateString("sv-SE", { timeZone }))}</span></Link></li>); })}</ul>
  );
}
