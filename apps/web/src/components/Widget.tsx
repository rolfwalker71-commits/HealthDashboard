import { useEffect } from "react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router-dom";
import { MetricChart } from "./MetricChart";
import { Card, Empty, ErrorBox, Spinner } from "./ui";
import { defaultStat, formatValue, type Stat } from "../lib/catalog";
import { formatDateTime } from "../lib/format";
import { loadOffline, saveOffline } from "../lib/offline";
import { defaultBucket, rangeToDates, type Bucket, type RangeKey } from "../lib/range";
import { useCatalogMap, useLatest, useSeries } from "../lib/queries";
import type { Series, Widget } from "../lib/types";

export const WIDGET_KINDS: Widget["kind"][] = ["bar", "trend", "number"];

export function widgetTitle(w: Widget, name: (id: string) => string): string {
  return w.title || (typeof w.config.type === "string" ? name(w.config.type) : w.kind);
}

export function WidgetCard({ widget, timeZone }: { widget: Widget; timeZone: string }) {
  const { t } = useTranslation();
  const { map, name } = useCatalogMap();
  const type = String(widget.config.type ?? "");
  const spec = map.get(type);
  const stat = (widget.config.stat as Stat | undefined) ?? defaultStat(spec);
  const range = (widget.config.range as RangeKey | undefined) ?? "30d";
  const bucket = (widget.config.bucket as Bucket | undefined) ?? defaultBucket(range);
  const title = widgetTitle(widget, name);

  return (
    <Card className="flex h-full min-h-40 flex-col gap-2">
      <div className="flex items-start justify-between gap-2">
        <h2 className="text-sm font-medium">{title}</h2>
        {type && <Link to={`/gesundheit/${encodeURIComponent(type)}`} className="text-xs text-brand-700 underline dark:text-brand-300">{t("common.details")}</Link>}
      </div>
      {widget.kind === "number" && stat === "latest" ? <LatestBody type={type} timeZone={timeZone} /> : null}
      {widget.kind === "number" && stat !== "latest" ? <StatBody type={type} stat={stat} range={range} /> : null}
      {(widget.kind === "trend" || widget.kind === "bar") && (
        <SeriesBody type={type} kind={widget.kind === "bar" ? "bar" : "line"} stat={stat === "latest" ? "avg" : stat} range={range} bucket={bucket} height={widget.height * 150} />
      )}
      {!["number", "trend", "bar"].includes(widget.kind) && <Empty>{t("widget.unavailable")}</Empty>}
    </Card>
  );
}

function LatestBody({ type, timeZone }: { type: string; timeZone: string }) {
  const { t } = useTranslation();
  const { map } = useCatalogMap();
  const q = useLatest([type]);
  const spec = map.get(type);
  const row = q.data?.[0];
  useEffect(() => { if (row) saveOffline(`latest:${type}`, row); }, [row, type]);
  if (q.isPending) return <Spinner />;
  if (q.isError) {
    const off = loadOffline<typeof row>(`latest:${type}`);
    if (off?.value) return <BigNumber value={formatValue(spec, type, off.value.value)} sub={t("widget.offlineStand", { date: formatDateTime(off.at, timeZone) })} />;
    return <ErrorBox error={q.error} />;
  }
  if (!row) return <Empty>{t("common.noData")}</Empty>;
  return <BigNumber value={formatValue(spec, type, row.value)} sub={formatDateTime(row.at, timeZone)} />;
}

function StatBody({ type, stat, range }: { type: string; stat: Stat; range: RangeKey }) {
  const { t } = useTranslation();
  const { map } = useCatalogMap();
  const { from, to } = rangeToDates(range);
  const q = useSeries(type, from, to, "year");
  if (q.isPending) return <Spinner />;
  if (q.isError) return <ErrorBox error={q.error} />;
  const pts = q.data.points;
  if (!pts.length) return <Empty>{t("common.noData")}</Empty>;
  const sum = pts.reduce((a, p) => a + (p.sum ?? 0), 0);
  const n = pts.reduce((a, p) => a + p.count, 0);
  const value = stat === "sum" ? sum : stat === "min" ? Math.min(...pts.map((p) => p.min ?? Infinity)) : stat === "max" ? Math.max(...pts.map((p) => p.max ?? -Infinity)) : (pts.reduce((a, p) => a + (p.avg ?? 0) * p.count, 0) / (n || 1));
  return <BigNumber value={formatValue(map.get(type), type, value)} sub={t(`range.${range}`)} />;
}

function SeriesBody({ type, kind, stat, range, bucket, height }: { type: string; kind: "line" | "bar"; stat: Stat; range: RangeKey; bucket: Bucket; height: number }) {
  const { t } = useTranslation();
  const { map } = useCatalogMap();
  const { from, to } = rangeToDates(range);
  const q = useSeries(type, from, to, bucket);
  const key = `series:${type}:${range}:${bucket}`;
  useEffect(() => { if (q.data) saveOffline(key, q.data); }, [q.data, key]);
  if (q.isPending) return <Spinner />;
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
      <MetricChart series={data} type={map.get(type)} stat={stat} kind={kind} height={Math.max(height, 150)} />
      {stale && <p className="muted text-xs">{t("widget.offlineStand", { date: formatDateTime(stale) })}</p>}
    </div>
  );
}

function BigNumber({ value, sub }: { value: string; sub?: string }) {
  return (
    <div className="mt-auto">
      <div className="text-3xl font-semibold tracking-tight">{value}</div>
      {sub && <div className="muted text-xs">{sub}</div>}
    </div>
  );
}
