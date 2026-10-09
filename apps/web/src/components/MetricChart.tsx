import { useMemo } from "react";
import { useTranslation } from "react-i18next";
import { Chart } from "./Chart";
import { toneColor } from "../lib/colors";
import { displayValue, formatValue, pointValue, type Stat } from "../lib/catalog";
import { formatDay, formatNumber } from "../lib/format";
import type { CatalogType, Series } from "../lib/types";

/** Linien-/Balkendiagramm einer Zeitreihe. Fehlende Tage bleiben Lücken (keine Nullwerte). */
export function MetricChart({ series, type, stat, kind, height, color: colorProp }: {
  series: Series; type: CatalogType | undefined; stat: Stat; kind: "line" | "bar"; height?: number; color?: string;
}) {
  const { t } = useTranslation();
  const option = useMemo(() => {
    const color = colorProp ?? toneColor(type?.group);
    const data = series.points.map((p) => {
      const v = pointValue(p, stat);
      return [p.bucket, v === null ? null : displayValue(type, series.type, v).value] as [string, number | null];
    });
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
        type: kind, data, showSymbol: false, symbolSize: 7, smooth: kind === "line" ? 0.35 : false, smoothMonotone: "x", connectNulls: false,
        ...(kind === "bar"
          ? { barMaxWidth: 16, itemStyle: { color, borderRadius: [3, 3, 0, 0] }, emphasis: { itemStyle: { color } } }
          : { lineStyle: { width: 1.75, color }, itemStyle: { color, borderColor: "transparent" },
              areaStyle: { color: { type: "linear", x: 0, y: 0, x2: 0, y2: 1, colorStops: [{ offset: 0, color: `${color}55` }, { offset: 1, color: `${color}00` }] } } }),
      }],
    };
  }, [series, type, stat, kind, colorProp]);
  return <Chart option={option} height={height} ariaLabel={t("health.chartLabel", { name: type?.name.de ?? series.type, count: series.points.length })} />;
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
