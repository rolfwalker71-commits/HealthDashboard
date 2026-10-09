import { useMemo } from "react";
import { useTranslation } from "react-i18next";
import { Chart } from "./Chart";
import { formatNumber } from "../lib/format";
import type { RouteData } from "../lib/types";

type Metric = "alt" | "speed" | "hr";

/** Höhenprofil, Geschwindigkeit und Puls entlang der Strecke (x = Distanz). Lücken bleiben Lücken. */
export function RouteChart({ route, metric, onHover, height = 180 }: {
  route: RouteData; metric: Metric; onHover?: (index: number | null) => void; height?: number;
}) {
  const { t } = useTranslation();
  const option = useMemo(() => {
    const data = route.profile.map((p) => {
      const v = metric === "speed" ? (p.speed == null ? null : p.speed * 3.6) : metric === "hr" ? p.hr : p.alt;
      return [p.d / 1000, v];
    });
    const unit = metric === "alt" ? "m" : metric === "speed" ? "km/h" : "/min";
    return {
      tooltip: { trigger: "axis", valueFormatter: (v: number | null) => (v == null ? "–" : `${formatNumber(Number(v), 1)} ${unit}`),
        formatter: undefined },
      xAxis: { type: "value", name: "km", min: 0, axisLabel: { formatter: (v: number) => formatNumber(v, 1) } },
      yAxis: { type: "value", scale: true, name: unit, nameTextStyle: { align: "left" } },
      series: [{ type: "line", data, showSymbol: false, connectNulls: false, lineStyle: { width: 2 },
        areaStyle: metric === "alt" ? { opacity: 0.15 } : undefined,
        color: metric === "hr" ? "#ef4444" : metric === "speed" ? "#6366f1" : undefined }],
    };
  }, [route, metric]);
  return (
    <div onMouseLeave={() => onHover?.(null)} onMouseMove={(e) => {
      if (!onHover) return;
      const r = e.currentTarget.getBoundingClientRect();
      const frac = Math.min(1, Math.max(0, (e.clientX - r.left - 40) / Math.max(1, r.width - 56)));
      onHover(Math.round(frac * (route.profile.length - 1)));
    }}>
      <Chart option={option} height={height} ariaLabel={t(`route.chart.${metric}`)} />
    </div>
  );
}
