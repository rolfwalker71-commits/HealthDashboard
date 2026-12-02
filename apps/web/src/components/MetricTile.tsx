import { useMemo, type CSSProperties, type KeyboardEvent } from "react";
import { useTranslation } from "react-i18next";
import { DeltaChip } from "./DeltaChip";
import { OriginBadge } from "./OriginBadge";
import { Sparkline, useScrub } from "./Sparkline";
import { valueParts } from "../lib/catalog";
import { solidColor } from "../lib/colors";
import { formatDay, formatNumber } from "../lib/format";
import { useCatalogMap, useSparklines } from "../lib/queries";
import { daysBetween, denseSeries, fetchWindow, sparkStats, toneOfType, type SparkRange, type SparkStats } from "../lib/spark";
import type { CatalogType } from "../lib/types";

/** Eine Messgrösse mit Verlauf im gewählten Zeitraum (Werte, Tage) und Kennzahlen gegenüber den 28 Tagen davor. */
export interface MetricItem {
  id: string; spec: CatalogType; name: string; tone: string; count: number;
  values: (number | null)[]; days: string[]; stats: SparkStats; origins?: string[];
}

/** Lädt die Verläufe der angegebenen Messgrössen in einem Sammelabruf und bereitet sie für Kacheln und Zeilen auf. */
export function useMetricItems(rows: { type: string; count: number }[], range: SparkRange) {
  const { map, name } = useCatalogMap();
  const win = useMemo(() => fetchWindow(range), [range]);
  const usable = useMemo(() => rows.filter((r) => map.has(r.type)), [rows, map]);
  const sparks = useSparklines(useMemo(() => usable.map((r) => r.type), [usable]), win.from, win.to);
  const items = useMemo<MetricItem[]>(() => {
    const days = daysBetween(win.from, win.to);
    return usable.map((r) => {
      const spec = map.get(r.type)!;
      const series = sparks.data.get(r.type);
      const full = series ? denseSeries(series.points, spec, days) : days.map(() => null);
      // Kumulative Werte: der heutige Tag ist unvollständig und bekommt keine Abweichung.
      const stats = sparkStats(full, spec.aggregation === "sum" && full[full.length - 1] !== null);
      const cut = Math.max(0, full.length - win.show);
      return { id: r.type, spec, name: name(r.type), tone: toneOfType(r.type, spec.group), count: r.count,
        origins: series?.origins, values: full.slice(cut), days: days.slice(cut), stats: { ...stats, lastIdx: stats.lastIdx - cut } };
    });
  }, [usable, map, name, sparks.data, win]);
  return { items, pending: sparks.pending, error: sparks.error };
}

const activate = (fn: () => void) => (e: KeyboardEvent) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); fn(); } };

/** Zahl mit kleiner Einheit. */
export function Value({ item, v, size = "text-6xl", tint }: { item: MetricItem; v: number | null; size?: string; tint?: string }) {
  const p = valueParts(item.spec, item.id, v);
  return (
    <span className="inline-flex items-baseline gap-1.5">
      <span className={`stat-value ${size}`} style={tint ? { color: tint } : undefined}>{p.num}</span>
      {p.unit && <span className="text-sm font-semibold opacity-80">{p.unit}</span>}
    </span>
  );
}

/** Farbfeld mit Wert, Abweichung und Verlauf; folgt beim Überfahren dem markierten Tag. */
export function MetricTile({ item, index = 0, onOpen, showCount = true, height = 64 }: {
  item: MetricItem; index?: number; onOpen: () => void; showCount?: boolean; height?: number;
}) {
  const { t } = useTranslation();
  const s = useScrub(item.values);
  const shown = s.idx !== null ? item.values[s.idx] : item.stats.last;
  const when = s.idx !== null ? formatDay(item.days[s.idx]) : item.stats.partial ? t("spark.partialToday") : item.stats.lastIdx >= 0 ? formatDay(item.days[item.stats.lastIdx]) : "";
  const fill = solidColor(item.tone);
  return (
    <div role="button" tabIndex={0} onClick={onOpen} onKeyDown={activate(onOpen)} aria-label={t("health.open", { name: item.name })}
      className="tile tile-pressable grid content-start gap-2" style={{ "--fill": fill, "--ring": fill } as CSSProperties}>
      <div className="flex items-start justify-between gap-2">
        <span className="text-[15px] font-bold leading-tight">{item.name}</span>
        <DeltaChip pct={item.stats.pct} type={item.id} onColor />
      </div>
      <div className="flex items-end justify-between gap-2"><Value item={item} v={shown} /></div>
      <div className="flex items-center justify-between gap-2"><span className="tile-muted text-xs font-semibold tabular-nums">{when}</span><OriginBadge origins={item.origins} /></div>
      <Sparkline values={item.values} color="#fff" band={item.stats.band} bars={item.spec.aggregation === "sum"} height={height}
        idx={s.idx} onFrac={s.set} delay={(index % 12) * 0.04} label={t("health.spark", { name: item.name })} />
      {showCount && <span className="tile-muted text-xs">{t("health.samples", { count: formatNumber(item.count, 0) })}</span>}
    </div>
  );
}
