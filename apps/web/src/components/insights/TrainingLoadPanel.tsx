import { useMemo } from "react";
import { useTranslation } from "react-i18next";
import { Chart } from "../Chart";
import { Card } from "../ui";
import { formatDay, formatNumber } from "../../lib/format";
import { inkColor, toneColor } from "../../lib/colors";
import { useTrainingLoad, type TrainingLoad } from "../../lib/insights";

const STATUS_COLOR: Record<TrainingLoad["status"], string> = { unknown: "#8b92a1", low: "#4c9aff", optimal: "#3fcf8e", high: "#f5a524", very_high: "#ff6b7a" };

/** Skala 0 bis 2,0 mit den Zonen niedrig (<0,8), ausgewogen (0,8–1,3), erhöht (1,3–1,5), stark erhöht (>1,5). */
function RatioGauge({ ratio }: { ratio: number | null }) {
  const zones = [[0, 0.8, "#4c9aff"], [0.8, 1.3, "#3fcf8e"], [1.3, 1.5, "#f5a524"], [1.5, 2, "#ff6b7a"]] as const;
  const pos = ratio === null ? null : Math.min(2, Math.max(0, ratio)) / 2 * 100;
  return (
    <div className="relative mt-2 h-3 w-full overflow-hidden rounded-full" role="img" aria-label={ratio === null ? "–" : String(ratio)}>
      <div className="absolute inset-0 flex gap-px">{zones.map(([a, b, c]) => <div key={a} style={{ width: `${((b - a) / 2) * 100}%`, background: c, opacity: 0.85 }} />)}</div>
      {pos !== null && <div className="absolute top-0 h-full w-1 -translate-x-1/2 rounded bg-white shadow" style={{ left: `${pos}%`, boxShadow: "0 0 0 1.5px var(--bg)" }} />}
    </div>
  );
}

export function TrainingLoadPanel() {
  const { t } = useTranslation();
  const q = useTrainingLoad();
  const tone = toneColor("activity");
  const d = q.data;
  const option = useMemo(() => d && ({
    grid: { top: 24, left: 4, right: 10, bottom: 4, containLabel: true },
    xAxis: { type: "category", data: d.weeks.map((w) => formatDay(w.week).slice(0, 5)) },
    yAxis: { type: "value", name: t("load.unit"), nameTextStyle: { align: "left", fontSize: 11 } },
    tooltip: { trigger: "axis", formatter: (p: { dataIndex: number }[]) => { const w = d.weeks[p[0].dataIndex]; return `<div style="font-size:11px;opacity:.7">${t("load.week", { date: formatDay(w.week) })}</div><b>${w.load} ${t("load.unit")}</b><br/>${w.count} × · ${w.minutes} min · ${formatNumber(w.distance_km, 1)} km`; } },
    series: [{ type: "bar", data: d.weeks.map((w) => w.load), barMaxWidth: 22, itemStyle: { color: tone, borderRadius: [3, 3, 0, 0] } }],
  }), [d, t, tone]);
  if (q.isError) return null;
  if (q.isPending) return <Card className="h-56 animate-pulse" aria-hidden />;
  return (
    <Card className="panel-tone" style={{ "--tone": tone } as React.CSSProperties}>
      <h2 className="panel-title">{t("load.title")}</h2>
      <div className="mt-3 grid gap-4 lg:grid-cols-[minmax(0,1fr)_minmax(0,18rem)]">
        <div>
          <div className="muted text-xs">{t("load.weekly")}</div>
          {option && <Chart option={option} height={180} ariaLabel={t("load.title")} />}
        </div>
        <div className="space-y-3">
          <dl className="grid grid-cols-3 gap-2 text-center">
            <div><dt className="muted text-[11px]">{t("load.acute")}</dt><dd className="stat-value text-3xl" style={{ color: inkColor("activity") }}>{d!.acute_load}</dd></div>
            <div><dt className="muted text-[11px]">{t("load.chronic")}</dt><dd className="stat-value text-3xl" style={{ color: inkColor("activity") }}>{d!.chronic_load}</dd></div>
            <div><dt className="muted text-[11px]">{t("load.rest")}</dt><dd className="stat-value text-3xl" style={{ color: inkColor("activity") }}>{d!.rest_days_7d}</dd></div>
          </dl>
          <div>
            <div className="flex items-baseline justify-between"><span className="muted text-xs">{t("load.ratio")}</span>
              <span className="text-sm font-semibold" style={{ color: STATUS_COLOR[d!.status] }}>{d!.ratio !== null && `${formatNumber(d!.ratio, 2)} · `}{t(`load.status.${d!.status}`)}</span></div>
            <RatioGauge ratio={d!.ratio} />
            <p className="muted mt-2 text-xs">{t(`load.hint.${d!.status}`)}</p>
          </div>
        </div>
      </div>
      <p className="muted mt-2 text-[11px]">{t("load.method")}</p>
    </Card>
  );
}
