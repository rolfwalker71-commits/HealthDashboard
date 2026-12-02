import { TypeOrigins } from "../components/OriginBadge";
import { FoundCorrelations } from "../components/insights/FoundCorrelations";
import { useQuery } from "@tanstack/react-query";
import { Download } from "lucide-react";
import { useMemo, useState } from "react";
import { useTranslation } from "react-i18next";
import { Chart, seriesColors } from "../components/Chart";
import { Button, Card, Empty, ErrorBox, PageHeader, Segmented, Select, Spinner } from "../components/ui";
import { api, getToken, refreshAccess, withOwner } from "../lib/api";
import { currentLang } from "../i18n";
import { formatDay, formatNumber } from "../lib/format";
import { BUCKETS, RANGES, defaultBucket, rangeToDates, type Bucket, type RangeKey } from "../lib/range";
import { useCatalogMap, useTypesWithData } from "../lib/queries";
import type { AnalysisSeries, AnalysisStats, Correlation, VirtualSeries } from "../lib/types";


function useOptions() {
  const types = useTypesWithData();
  const { map, name } = useCatalogMap();
  const virt = useQuery({ queryKey: ["analysis", "catalog"], queryFn: () => api<VirtualSeries[]>("/analysis/catalog"), staleTime: Infinity });
  const lang = currentLang();
  const list = [
    ...(types.data ?? []).filter((x) => map.get(x.type)?.kind !== "workout").map((x) => ({ id: x.type, label: name(x.type) })),
    ...(virt.data ?? []).map((v) => ({ id: v.id, label: `${v.name[lang]} (${lang === "de" ? "abgeleitet" : "derived"})` })),
  ].sort((a, b) => a.label.localeCompare(b.label));
  return { list, pending: types.isPending || virt.isPending, label: (id: string) => list.find((x) => x.id === id)?.label ?? name(id) };
}

export function AnalysisPage() {
  const { t } = useTranslation();
  const opts = useOptions();
  const [sel, setSel] = useState<string[]>([]);
  const [range, setRange] = useState<RangeKey>("1y");
  const [bucketOv, setBucket] = useState<Bucket | null>(null);
  const bucket = bucketOv ?? (range === "all" ? "month" : range === "1y" ? "week" : defaultBucket(range) === "week" ? "day" : "day");
  const { from, to } = rangeToDates(range);
  const range_ = `${from ? `&from=${from}` : ""}&to=${to}&bucket=${bucket}`;
  const q = useQuery({ queryKey: ["analysis", "series", sel.join(","), range_], enabled: sel.length > 0, queryFn: () => api<AnalysisSeries>(`/analysis/series?types=${sel.map(encodeURIComponent).join(",")}${range_}`) });

  const add = (id: string) => id && !sel.includes(id) && sel.length < 8 && setSel([...sel, id]);
  const units = [...new Set(q.data?.series.map((s) => s.unit ?? "") ?? [])];
  const option = useMemo(() => {
    if (!q.data) return null;
    const axisOf = (u: string) => Math.min(units.indexOf(u), 1); // höchstens zwei Achsen; weitere Einheiten teilen die zweite
    return {
      legend: { top: 0, textStyle: { color: "#93a3b8" } },
      tooltip: { trigger: "axis" },
      dataZoom: [{ type: "inside" }],
      xAxis: { type: "time" },
      yAxis: [0, 1].slice(0, Math.min(units.length, 2)).map((i) => ({ type: "value", scale: true, name: units[i], position: i === 0 ? "left" : "right" })),
      series: q.data.series.map((s, i) => ({
        name: `${opts.label(s.type)} (${t(`stat.${s.stat}`)})`, type: s.stat === "sum" && q.data!.series.length === 1 ? "bar" : "line", yAxisIndex: axisOf(s.unit ?? ""),
        color: seriesColors()[i % 8], showSymbol: q.data!.buckets.length < 60, connectNulls: false,
        data: q.data!.buckets.map((b, k) => [b, s.values[k]]),
      })),
    };
  }, [q.data, units, opts, t]);

  const download = async (format: "csv" | "json") => {
    const r = await fetch(`/api/v1${withOwner(`/analysis/export?types=${sel.join(",")}${range_}&format=${format}`)}`, { headers: await authHeader() });
    const blob = await r.blob();
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob); a.download = `health-export.${format}`; a.click(); URL.revokeObjectURL(a.href);
  };

  return (
    <div className="space-y-4">
      <PageHeader title={t("nav.analysis")} />
      <Card className="space-y-3">
        <h2 className="font-medium">{t("analysis.series")}</h2>
        <div className="flex flex-wrap gap-2">
          {sel.map((id, i) => <button key={id} onClick={() => setSel(sel.filter((x) => x !== id))} aria-label={t("analysis.remove", { name: opts.label(id) })} className="min-h-9 rounded-full px-3 text-sm text-white" style={{ background: seriesColors()[i % 8] }}>{opts.label(id)} ✕</button>)}
          {sel.length === 0 && <span className="muted text-sm">{t("analysis.pick")}</span>}
        </div>
        <div className="max-w-md"><Select label={t("analysis.add")} value="" onChange={(e) => add(e.target.value)} disabled={opts.pending}>
          <option value="">{opts.pending ? t("common.loading") : t("analysis.choose")}</option>{opts.list.filter((o) => !sel.includes(o.id)).map((o) => <option key={o.id} value={o.id}>{o.label}</option>)}</Select></div>
        <div className="flex flex-wrap items-center gap-3">
          <Segmented label={t("dashboard.range")} value={range} onChange={(r) => { setRange(r); setBucket(null); }} options={RANGES.map((r) => ({ value: r, label: t(`range.${r}`) }))} />
          <Select aria-label={t("health.interval")} value={bucket} onChange={(e) => setBucket(e.target.value as Bucket)} className="!w-auto">{BUCKETS.map((b) => <option key={b} value={b}>{t(`bucket.${b}`)}</option>)}</Select>
          {sel.length > 0 && <><Button variant="secondary" onClick={() => void download("csv")}><Download className="size-4" aria-hidden />CSV</Button><Button variant="secondary" onClick={() => void download("json")}><Download className="size-4" aria-hidden />JSON</Button></>}
        </div>
      </Card>
      {sel.length === 0 ? <Empty>{t("analysis.empty")}</Empty> : q.isPending ? <Spinner /> : q.isError ? <ErrorBox error={q.error} /> : q.data.buckets.length === 0 ? <Empty>{t("common.noData")}</Empty> : (
        <>
          <Card>{option && <Chart option={option} height={340} ariaLabel={t("analysis.chartLabel", { count: sel.length })} />}<p className="muted mt-2 text-xs">{t("health.missingNote")}</p></Card>
          <div className="grid gap-3 lg:grid-cols-2">{q.data.series.map((s) => <StatsCard key={s.type} type={s.type} stat={s.stat} range_={range_} label={opts.label(s.type)} />)}</div>
        </>
      )}
      <FoundCorrelations />
      <CorrelationPanel opts={opts} range_={range_} initial={sel} />
    </div>
  );
}

async function authHeader(): Promise<Record<string, string>> {
  const token = getToken() ?? (await refreshAccess());
  return { "X-Requested-With": "health-web", ...(token ? { Authorization: `Bearer ${token}` } : {}) };
}

function StatsCard({ type, stat, range_, label }: { type: string; stat: string; range_: string; label: string }) {
  const { t } = useTranslation();
  const q = useQuery({ queryKey: ["analysis", "stats", type, stat, range_], queryFn: () => api<AnalysisStats>(`/analysis/stats?type=${encodeURIComponent(type)}&stat=${stat}${range_}`) });
  if (q.isPending) return <Card><Spinner /></Card>;
  if (q.isError) return <Card><ErrorBox error={q.error} /></Card>;
  const s = q.data, f = (v: number | null) => (v == null ? "–" : formatNumber(v, Math.abs(v) >= 100 ? 0 : 2));
  const rows: [string, string][] = [[t("stats.n"), String(s.n)], [t("health.min"), f(s.min)], [t("health.max"), f(s.max)], [t("stats.mean"), f(s.mean)], [t("stats.median"), f(s.median)],
    [t("stats.sum"), f(s.sum)], [t("stats.stddev"), f(s.stddev)], [t("stats.trend"), s.trend_slope_per_interval == null ? "–" : `${s.trend_slope_per_interval > 0 ? "+" : ""}${f(s.trend_slope_per_interval)} / ${t("stats.interval")}`],
    [t("stats.change"), s.half_change_ratio == null ? "–" : `${s.half_change_ratio > 0 ? "+" : ""}${formatNumber(s.half_change_ratio * 100, 1)} %`]];
  return (
    <Card><h3 className="mb-2 flex flex-wrap items-center gap-2 font-medium">{label} <span className="muted text-xs">({t(`stat.${stat}`)})</span><TypeOrigins types={[type]} /></h3>
      <dl className="grid grid-cols-3 gap-x-3 gap-y-2 text-sm">{rows.map(([k, v]) => <div key={k}><dt className="muted text-xs">{k}</dt><dd className="font-medium">{v}</dd></div>)}</dl>
      {s.first && s.last && <p className="muted mt-2 text-xs">{formatDay(s.first)} – {formatDay(s.last)}</p>}</Card>
  );
}

function CorrelationPanel({ opts, range_, initial }: { opts: ReturnType<typeof useOptions>; range_: string; initial: string[] }) {
  const { t } = useTranslation();
  const [a, setA] = useState(""); const [b, setB] = useState(""); const [lag, setLag] = useState(0);
  const A = a || initial[0] || "", B = b || initial[1] || "";
  const q = useQuery({ queryKey: ["analysis", "corr", A, B, lag, range_], enabled: !!A && !!B && A !== B, queryFn: () => api<Correlation>(`/analysis/correlation?a=${encodeURIComponent(A)}&b=${encodeURIComponent(B)}&lag=${lag}${range_}`) });
  const scatter = useMemo(() => q.data?.points ? ({ tooltip: { trigger: "item" }, xAxis: { type: "value", scale: true, name: opts.label(A) }, yAxis: { type: "value", scale: true, name: opts.label(B) },
    series: [{ type: "scatter", symbolSize: 7, data: q.data.points.map((p) => [p.x, p.y]) }] }) : null, [q.data, A, B, opts]);
  const strength = (r: number) => (Math.abs(r) >= 0.7 ? t("corr.strong") : Math.abs(r) >= 0.4 ? t("corr.moderate") : t("corr.weak"));
  return (
    <Card className="space-y-3">
      <h2 className="font-medium">{t("corr.title")}</h2>
      <div className="grid gap-3 sm:grid-cols-3">
        <Select label={t("corr.a")} value={A} onChange={(e) => setA(e.target.value)}><option value="">–</option>{opts.list.map((o) => <option key={o.id} value={o.id}>{o.label}</option>)}</Select>
        <Select label={t("corr.b")} value={B} onChange={(e) => setB(e.target.value)}><option value="">–</option>{opts.list.map((o) => <option key={o.id} value={o.id}>{o.label}</option>)}</Select>
        <Select label={t("corr.lag")} value={String(lag)} onChange={(e) => setLag(Number(e.target.value))}>{[0, 1, 2, 3, 7].map((l) => <option key={l} value={l}>{l === 0 ? t("corr.sameInterval") : t("corr.after", { n: l })}</option>)}</Select>
      </div>
      {!A || !B || A === B ? <p className="muted text-sm">{t("corr.pick")}</p> : q.isPending ? <Spinner /> : q.isError ? <ErrorBox error={q.error} /> : !q.data.enough_data ? <Empty>{t("corr.notEnough", { n: q.data.n })}</Empty> : (
        <>
          <dl className="grid grid-cols-2 gap-3 sm:grid-cols-4 text-sm">
            <div><dt className="muted text-xs">{t("corr.pearson")}</dt><dd className="stat-value text-3xl text-[var(--tone,var(--accent))]">{formatNumber(q.data.pearson ?? 0, 2)}</dd><dd className="muted text-xs">{strength(q.data.pearson ?? 0)}</dd></div>
            <div><dt className="muted text-xs">{t("corr.spearman")}</dt><dd className="stat-value text-3xl text-[var(--tone,var(--accent))]">{formatNumber(q.data.spearman ?? 0, 2)}</dd></div>
            <div><dt className="muted text-xs">{t("corr.p")}</dt><dd className="stat-value text-3xl text-[var(--tone,var(--accent))]">{q.data.p_value == null ? "–" : q.data.p_value < 0.001 ? "< 0.001" : formatNumber(q.data.p_value, 3)}</dd></div>
            <div><dt className="muted text-xs">{t("corr.n")}</dt><dd className="stat-value text-3xl text-[var(--tone,var(--accent))]">{q.data.n}</dd></div>
          </dl>
          {scatter && <Chart option={scatter} height={260} ariaLabel={t("corr.title")} />}
        </>
      )}
      <p role="note" className="rounded-md bg-amber-50 p-3 text-sm text-amber-900 dark:bg-amber-950 dark:text-amber-200">{t("corr.warning")}</p>
    </Card>
  );
}
