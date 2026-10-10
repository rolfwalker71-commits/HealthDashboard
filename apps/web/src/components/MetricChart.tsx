import { useMemo } from "react";
import { useTranslation } from "react-i18next";
import { Chart } from "./Chart";
import { toneColor } from "../lib/colors";
import { REFERENCE_BANDS, outlierIndexes, type Annotation } from "../lib/insights";
import { displayValue, formatValue, pointValue, type Stat } from "../lib/catalog";
import { formatDay, formatNumber } from "../lib/format";
import type { CatalogType, Series } from "../lib/types";

/** Linien-/Balkendiagramm einer Zeitreihe. Fehlende Tage bleiben Lücken (keine Nullwerte). */
export function MetricChart({ series, type, stat, kind, height, color: colorProp, compare, compareShiftDays = 0, annotations, band = true, outliers = false, onColor = false }: {
  series: Series; type: CatalogType | undefined; stat: Stat; kind: "line" | "bar"; height?: number; color?: string; onColor?: boolean;
  /** Vorperiode, wird um `compareShiftDays` nach rechts geschoben und gestrichelt gezeichnet. */
  compare?: Series; compareShiftDays?: number; annotations?: Annotation[]; band?: boolean; outliers?: boolean;
}) {
  const { t } = useTranslation();
  const option = useMemo(() => {
    const color = colorProp ?? toneColor(type?.group);
    const data = series.points.map((p) => {
      const v = pointValue(p, stat);
      return [p.bucket, v === null ? null : displayValue(type, series.type, v).value] as [string, number | null];
    });
    const prev = compare ? compare.points.map((p) => {
      const v = pointValue(p, stat);
      const d = new Date(`${p.bucket}T12:00:00Z`); d.setUTCDate(d.getUTCDate() + compareShiftDays);
      return [d.toISOString().slice(0, 10), v === null ? null : displayValue(type, compare.type, v).value] as [string, number | null];
    }) : null;
    const ref = band ? REFERENCE_BANDS[series.type] : undefined;
    const odd = outliers && kind === "line" ? new Set(outlierIndexes(data.map((d) => d[1]))) : null;
    const marks = (annotations ?? []).filter((a) => data.length && a.day >= data[0][0] && a.day <= data[data.length - 1][0]);
    const unit = displayValue(type, series.type, series.points.find((p) => p.sum !== null)?.sum ?? 1).unit;
    return {
      grid: { top: 26, left: 4, right: 12, bottom: 4, containLabel: true },
      tooltip: {
        trigger: "axis",
        formatter: (params: { axisValue: number; value: [string, number | null]; marker: string }[]) => {
          const p = params[0];
          if (!p) return "";
          const v = p.value?.[1];
          const day = formatDay(new Date(p.axisValue).toISOString().slice(0, 10));
          return `<div style="font-size:11px;opacity:.7;margin-bottom:2px">${day}</div>${p.marker}<b>${v === null || v === undefined ? "–" : `${formatNumber(Number(v), 2)} ${unit}`.trim()}</b>`;
        },
      },
      xAxis: { type: "time", splitNumber: 6, axisLabel: { hideOverlap: true, showMinLabel: false, showMaxLabel: false,  formatter: (v: number) => formatDay(new Date(v).toISOString().slice(0, 10)).slice(0, 5) } },
      yAxis: { type: "value", scale: kind === "line", name: unit, nameGap: 10, nameTextStyle: { align: "left", fontSize: 11, padding: [0, 0, 0, 0] } },
      series: [{
        markLine: marks.length ? { silent: true, symbol: "none", data: marks.map((a) => ({ xAxis: a.day, name: a.title, lineStyle: { color: a.color ?? color, type: "dashed", width: 1.5 }, label: { formatter: a.title, color: a.color ?? color, fontSize: 11, position: "insideEndTop" } })) } : undefined,
        markArea: ref ? { silent: true, itemStyle: { color: `${color}14` }, data: [[{ yAxis: ref.low }, { yAxis: ref.high }]] } : undefined,
        type: kind, data, showSymbol: false, symbolSize: 7, smooth: kind === "line" ? 0.35 : false, smoothMonotone: "x", connectNulls: false,
        ...(odd && odd.size ? { markPoint: { silent: true, symbolSize: 9, itemStyle: { color: "#ff6b7a", borderColor: "#fff", borderWidth: 1 }, data: [...odd].map((i) => ({ coord: data[i] })) } } : {}),
        ...(kind === "bar"
          ? { barMaxWidth: 16, itemStyle: { color, borderRadius: [3, 3, 0, 0] }, emphasis: { itemStyle: { color } } }
          : { lineStyle: { width: 1.75, color }, itemStyle: { color, borderColor: "transparent" },
              areaStyle: { color: { type: "linear", x: 0, y: 0, x2: 0, y2: 1, colorStops: [{ offset: 0, color: `${color}55` }, { offset: 1, color: `${color}00` }] } } }),
      }, ...(prev ? [{ type: kind, data: prev, showSymbol: false, silent: true, smooth: kind === "line" ? 0.35 : false, smoothMonotone: "x", z: 1,
        lineStyle: { width: 1.25, type: "dashed", color: "#8b92a1" }, itemStyle: { color: "#8b92a1", opacity: 0.45 }, name: "prev" }] : [])],
    };
  }, [series, type, stat, kind, colorProp, compare, compareShiftDays, annotations, band, outliers]);
  const ref = band ? REFERENCE_BANDS[series.type] : undefined;
  const unit = displayValue(type, series.type, 1).unit;
  return (
    <>
      <Chart option={option} height={height} onColor={onColor} ariaLabel={t("health.chartLabel", { name: type?.name.de ?? series.type, count: series.points.length })} />
      {(ref || outliers) && <p className="muted mt-1 text-[11px]">{ref ? t("band.ref", { low: ref.low, high: ref.high, unit }) : ""}{ref && outliers ? " · " : ""}{outliers ? t("band.outliers") : ""}</p>}
    </>
  );
}

export function summarize(series: Series, type: CatalogType | undefined, stat: Stat) {
  const vals = series.points.map((p) => pointValue(p, stat)).filter((v): v is number => v !== null);
  const f = (v: number | undefined) => (v === undefined ? "–" : formatValue(type, series.type, v));
  return {
    n: vals.length,
    min: f(vals.length ? Math.min(...vals) : undefined),
    max: f(vals.length ? Math.max(...vals) : undefined),
    avg: f(vals.length ? vals.reduce((a, b) => a + b, 0) / vals.length : undefined),
    last: f(vals.at(-1)),
  };
}
