import { useMemo } from "react";
import { useTranslation } from "react-i18next";
import { Chart } from "./Chart";
import { displayValue, formatValue, pointValue, type Stat } from "../lib/catalog";
import { formatDay, formatNumber } from "../lib/format";
import type { CatalogType, Series } from "../lib/types";

/** Linien-/Balkendiagramm einer Zeitreihe. Fehlende Tage bleiben Lücken (keine Nullwerte). */
export function MetricChart({ series, type, stat, kind, height }: {
  series: Series; type: CatalogType | undefined; stat: Stat; kind: "line" | "bar"; height?: number;
}) {
  const { t } = useTranslation();
  const option = useMemo(() => {
    const data = series.points.map((p) => {
      const v = pointValue(p, stat);
      return [p.bucket, v === null ? null : displayValue(type, series.type, v).value] as [string, number | null];
    });
    const unit = displayValue(type, series.type, series.points.find((p) => p.sum !== null)?.sum ?? 1).unit;
    return {
      tooltip: {
        trigger: "axis",
        valueFormatter: (v: number | null) => (v === null || v === undefined ? "–" : `${formatNumber(Number(v), 2)} ${unit}`.trim()),
      },
      xAxis: { type: "time", axisLabel: { formatter: (v: number) => formatDay(new Date(v).toISOString().slice(0, 10)).slice(0, 5) } },
      yAxis: { type: "value", scale: kind === "line", name: unit, nameTextStyle: { align: "left" } },
      series: [{
        type: kind, data, showSymbol: series.points.length < 40, smooth: false, connectNulls: false,
        ...(kind === "bar" ? { barMaxWidth: 18, itemStyle: { borderRadius: [4, 4, 0, 0] } } : { lineStyle: { width: 2 }, areaStyle: { opacity: 0.08 } }),
      }],
    };
  }, [series, type, stat, kind]);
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
