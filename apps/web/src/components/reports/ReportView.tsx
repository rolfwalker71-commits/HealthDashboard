import { ArrowDown, ArrowRight, ArrowUp } from "lucide-react";
import { useMemo } from "react";
import { useTranslation } from "react-i18next";
import { Chart } from "../Chart";
import { Card, Empty } from "../ui";
import { formatDateTime, formatDay, formatNumber } from "../../lib/format";
import { dailySeries, formatChange, formatHours, type Report, type TrendRow } from "../../lib/reports";

const UNIT_KEY: Record<string, string> = { "u.steps": "", "u.kcal": "kcal", "u.bpm": "/min", "u.ms": "ms", "u.kg": "kg", "u.h": "h" };
const DIGITS: Record<string, number> = { steps: 0, active_energy: 0, workouts: 0, sleep: 1 };

function Tile({ label, value, sub, note }: { label: string; value: string; sub?: string; note?: string }) {
  return (
    <Card className="space-y-1">
      <div className="muted text-xs">{label}</div>
      <div className="stat-value text-4xl text-[var(--tone,var(--accent))]">{value}</div>
      {sub && <div className="text-xs">{sub}</div>}
      {note && <div className="muted text-xs">{note}</div>}
    </Card>
  );
}

function DirectionIcon({ d }: { d: TrendRow["direction"] }) {
  const cls = "inline size-4 align-text-bottom";
  return d === "up" ? <ArrowUp className={cls} aria-hidden /> : d === "down" ? <ArrowDown className={cls} aria-hidden /> : <ArrowRight className={cls} aria-hidden />;
}

export function ReportView({ report, timeZone }: { report: Report; timeZone: string }) {
  const { t } = useTranslation();
  const d = report.data;
  const m = d.metrics;
  const days = (b: { days_with_data: number; period_days: number }) => t("reports.daysWithData", { have: b.days_with_data, total: b.period_days });

  const chart = (daily: [string, number][], kind: "bar" | "line", name: string, digits = 1) => {
    const data = dailySeries(daily, d.period.start, d.period.end);
    return {
      tooltip: { trigger: "axis", valueFormatter: (v: number | null) => (v === null || v === undefined ? "–" : formatNumber(v, digits)) },
      xAxis: { type: "category", data: data.map(([day]) => formatDay(day).slice(0, 6)), axisLabel: { hideOverlap: true } },
      yAxis: { type: "value", scale: kind === "line" },
      series: [{ name, type: kind, data: data.map(([, v]) => v), connectNulls: false, showSymbol: kind === "line" && data.length <= 62 }],
    };
  };
  const charts = useMemo(() => [
    { id: "steps", label: t("reports.chart.steps"), daily: m.steps.daily, kind: "bar" as const, digits: 0 },
    { id: "resting_hr", label: t("reports.chart.resting_hr"), daily: m.resting_hr.daily, kind: "line" as const, digits: 1 },
    { id: "weight", label: t("reports.chart.weight"), daily: m.weight.daily, kind: "line" as const, digits: 1 },
    { id: "sleep", label: t("reports.chart.sleep"), daily: m.sleep.daily, kind: "bar" as const, digits: 1 },
  ], [m, t]);

  return (
    <div className="space-y-6">
      <Card className="space-y-1 text-sm">
        <div><span className="muted">{t("reports.period")}: </span>{formatDay(d.period.start)} – {formatDay(d.period.end)} ({t("reports.daysCount", { count: d.period.days })})</div>
        <div><span className="muted">{t("reports.dataAsOf")}: </span>{report.data_as_of ? formatDateTime(report.data_as_of, timeZone) : t("reports.asOfUnknown")}</div>
        <div><span className="muted">{t("reports.created")}: </span>{formatDateTime(report.created_at, timeZone)}{report.automatic ? ` · ${t("reports.automatic")}` : ""}</div>
        <p className="muted pt-1 text-xs">{t("reports.disclaimer")}</p>
      </Card>

      <section aria-labelledby="rp-sum" className="space-y-3">
        <h2 id="rp-sum" className="text-lg font-semibold">{t("reports.section.summary")}</h2>
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          <Tile label={t("reports.sum.steps")} value={formatNumber(m.steps.total ?? NaN, 0)} sub={`${t("reports.perDay")}: ${formatNumber(m.steps.avg_per_day ?? NaN, 0)}`} note={days(m.steps)} />
          <Tile label={t("reports.sum.active_energy")} value={m.active_energy.total === null ? "–" : `${formatNumber(m.active_energy.total, 0)} kcal`} sub={`${t("reports.perDay")}: ${formatNumber(m.active_energy.avg_per_day ?? NaN, 0)} kcal`} note={days(m.active_energy)} />
          <Tile label={t("reports.sum.resting_hr")} value={m.resting_hr.mean === null ? "–" : `${formatNumber(m.resting_hr.mean, 1)} /min`} note={days(m.resting_hr)} />
          <Tile label={t("reports.sum.hrv")} value={m.hrv.mean === null ? "–" : `${formatNumber(m.hrv.mean, 1)} ms`} note={days(m.hrv)} />
          <Tile label={t("reports.sum.weight")} value={m.weight.last === null ? "–" : `${formatNumber(m.weight.last, 1)} kg`}
            sub={m.weight.change === null ? undefined : `${t("reports.sum.weightChange")}: ${m.weight.change > 0 ? "+" : ""}${formatNumber(m.weight.change, 1)} kg`} note={days(m.weight)} />
          <Tile label={t("reports.sum.sleep")} value={formatHours(m.sleep.avg_asleep_h)}
            sub={[m.sleep.avg_efficiency !== null ? `${t("reports.sum.efficiency")}: ${formatNumber(m.sleep.avg_efficiency, 0)} %` : null,
              m.sleep.regularity !== null ? `${t("reports.sum.regularity")}: ${formatNumber(m.sleep.regularity, 0)}` : null].filter(Boolean).join(" · ") || undefined}
            note={t("reports.nightsWithData", { have: m.sleep.nights, total: m.sleep.period_days })} />
        </div>
      </section>

      <section aria-labelledby="rp-trend" className="space-y-3">
        <h2 id="rp-trend" className="text-lg font-semibold">{t("reports.section.trends")}</h2>
        <p className="muted text-xs">{t("reports.trendIntro", { start: formatDay(d.previous_period.start), end: formatDay(d.previous_period.end) })}</p>
        <Card className="overflow-x-auto p-0">
          <table className="w-full text-sm">
            <thead><tr className="muted text-left text-xs">
              <th scope="col" className="p-3">{t("reports.col.metric")}</th><th scope="col" className="p-3">{t("reports.col.current")}</th>
              <th scope="col" className="p-3">{t("reports.col.previous")}</th><th scope="col" className="p-3">{t("reports.col.change")}</th>
            </tr></thead>
            <tbody>{d.trends.map((x) => {
              const unit = UNIT_KEY[x.unit] ? ` ${UNIT_KEY[x.unit]}` : "";
              const digits = DIGITS[x.metric] ?? 1;
              const fmt = (v: number | null) => (v === null ? "–" : `${formatNumber(v, x.metric === "sleep" ? 1 : digits)}${unit}`);
              return (
                <tr key={x.metric} className="border-t" style={{ borderColor: "var(--border)" }}>
                  <th scope="row" className="p-3 text-left font-normal">{t(`reports.metric.${x.metric}`)}</th>
                  <td className="p-3">{fmt(x.current)}</td><td className="p-3">{fmt(x.previous)}</td>
                  <td className="p-3">{x.change_pct === null ? <span className="muted">–</span> : <><DirectionIcon d={x.direction} /> {formatChange(x.change_pct)} <span className="muted">({t(`reports.dir.${x.direction}`)})</span></>}</td>
                </tr>
              );
            })}</tbody>
          </table>
        </Card>
        {d.trends.some((x) => x.change_pct === null) && <p className="muted text-xs">{t("reports.trendNone")}</p>}
      </section>

      <section aria-labelledby="rp-wk" className="space-y-3">
        <h2 id="rp-wk" className="text-lg font-semibold">{t("reports.section.workouts")}</h2>
        {m.workouts.by_sport.length === 0 ? <Empty>{t("reports.workoutsNone")}</Empty> : (
          <Card className="overflow-x-auto p-0">
            <table className="w-full text-sm">
              <thead><tr className="muted text-left text-xs"><th scope="col" className="p-3">{t("reports.col.sport")}</th><th scope="col" className="p-3">{t("reports.col.count")}</th>
                <th scope="col" className="p-3">{t("reports.col.distance")}</th><th scope="col" className="p-3">{t("reports.col.duration")}</th><th scope="col" className="p-3">{t("reports.col.energy")}</th></tr></thead>
              <tbody>{m.workouts.by_sport.map((s) => (
                <tr key={s.activity} className="border-t" style={{ borderColor: "var(--border)" }}>
                  <th scope="row" className="p-3 text-left font-normal">{t(`sport.${s.activity}`, { defaultValue: s.activity })}</th><td className="p-3">{s.count}</td>
                  <td className="p-3">{formatNumber(s.distance_km, 1)} km</td><td className="p-3">{formatNumber(s.duration_min, 0)} min</td><td className="p-3">{formatNumber(s.energy_kcal, 0)} kcal</td>
                </tr>))}
                <tr className="border-t font-medium" style={{ borderColor: "var(--border)" }}><th scope="row" className="p-3 text-left font-medium">{t("reports.total")}</th><td className="p-3">{m.workouts.total.count}</td>
                  <td className="p-3">{formatNumber(m.workouts.total.distance_km, 1)} km</td><td className="p-3">{formatNumber(m.workouts.total.duration_min, 0)} min</td><td className="p-3">{formatNumber(m.workouts.total.energy_kcal, 0)} kcal</td></tr>
              </tbody>
            </table>
          </Card>
        )}
      </section>

      <section aria-labelledby="rp-rings" className="space-y-3">
        <h2 id="rp-rings" className="text-lg font-semibold">{t("reports.section.rings")}</h2>
        {m.rings.days_with_data === 0 ? <Empty>{t("reports.ringsNone")}</Empty> : (
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            {(["all_days", "move_days", "exercise_days", "stand_days"] as const).map((k) => (
              <Tile key={k} label={t(`reports.rings.${k}`)} value={t("reports.ofDays", { have: m.rings[k], total: m.rings.days_with_data })} />
            ))}
          </div>
        )}
      </section>

      <section aria-labelledby="rp-miss" className="space-y-3">
        <h2 id="rp-miss" className="text-lg font-semibold">{t("reports.section.missing")}</h2>
        {d.missing.length === 0 ? <Empty>{t("reports.missingNone")}</Empty> : (
          <Card>
            <ul className="list-disc space-y-1 pl-5 text-sm">{d.missing.map((x) => (
              <li key={x.metric}>{x.no_data
                ? t("reports.missingNoData", { metric: t(`reports.metric.${x.metric}`) })
                : t("reports.missingLine", { metric: t(`reports.metric.${x.metric}`), missing: x.missing_days, total: x.period_days })}</li>
            ))}</ul>
          </Card>
        )}
      </section>

      <section aria-labelledby="rp-charts" className="space-y-3">
        <h2 id="rp-charts" className="text-lg font-semibold">{t("reports.section.charts")}</h2>
        <div className="grid gap-3 lg:grid-cols-2">
          {charts.map((c) => (
            <Card key={c.id} className="space-y-2">
              <h3 className="text-sm font-medium">{c.label}</h3>
              {c.daily.length === 0 ? <Empty>{t("reports.chartNoData")}</Empty> : <Chart option={chart(c.daily, c.kind, c.label, c.digits)} height={200} ariaLabel={t("reports.chartLabel", { name: c.label, start: formatDay(d.period.start), end: formatDay(d.period.end) })} />}
            </Card>
          ))}
        </div>
        <p className="muted text-xs">{t("reports.chartGaps")}</p>
      </section>

      {report.ai_comment && (
        <section aria-labelledby="rp-ai" className="space-y-3">
          <h2 id="rp-ai" className="text-lg font-semibold">{t("reports.section.ai")}</h2>
          <Card className="space-y-2 text-sm">
            {report.ai_comment.split(/\n{2,}/).map((p, i) => <p key={i}>{p}</p>)}
            <p className="muted text-xs">{t("reports.aiNote")}</p>
          </Card>
        </section>
      )}
    </div>
  );
}
