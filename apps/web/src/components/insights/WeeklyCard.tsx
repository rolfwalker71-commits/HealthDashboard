import { ArrowDown, ArrowUp } from "lucide-react";
import { useTranslation } from "react-i18next";
import { changePct, useWeeklySummary } from "../../lib/insights";
import { formatDay, formatNumber } from "../../lib/format";
import { toneColor } from "../../lib/colors";
import { Card } from "../ui";

function Tile({ label, value, sub, tone, pct }: { label: string; value: string; sub?: string; tone: string; pct?: number | null }) {
  const { t } = useTranslation();
  return (
    <div className="rounded-md border p-3" style={{ borderColor: "var(--border)", borderTop: `2px solid ${toneColor(tone)}` }}>
      <div className="muted text-xs">{label}</div>
      <div className="stat-value mt-1 text-4xl" style={{ color: toneColor(tone) }}>{value}</div>
      <div className="muted flex items-center gap-1 text-xs">
        {pct != null && Math.abs(pct) >= 0.5 && (pct > 0 ? <ArrowUp className="size-3" aria-hidden /> : <ArrowDown className="size-3" aria-hidden />)}
        {pct != null ? t("week.vsPrev", { pct: `${pct > 0 ? "+" : ""}${formatNumber(pct, 0)} %` }) : sub ?? ""}
      </div>
    </div>
  );
}

export function WeeklyCard() {
  const { t } = useTranslation();
  const q = useWeeklySummary();
  if (q.isError || q.isPending) return null;
  const w = q.data;
  if (w.steps_avg === null && w.sleep_avg_h === null && w.resting_hr_avg === null && !w.workouts) return null;
  const h = w.sleep_avg_h;
  return (
    <Card>
      <div className="flex items-center justify-between gap-2">
        <h2 className="panel-title">{t("week.title")}</h2>
        <span className="muted text-xs">{t("week.range", { from: formatDay(w.week_start), to: formatDay(w.week_end) })}</span>
      </div>
      <div className="mt-3 grid grid-cols-2 gap-3 lg:grid-cols-4">
        {w.steps_avg !== null && <Tile tone="activity" label={t("week.steps")} value={formatNumber(w.steps_avg, 0)} pct={changePct(w.steps_avg, w.steps_prev_avg)} />}
        {h !== null && <Tile tone="sleep" label={t("week.sleep")} value={`${Math.floor(h)}:${String(Math.round((h % 1) * 60)).padStart(2, "0")}`} sub="h:min" />}
        {w.resting_hr_avg !== null && <Tile tone="heart" label={t("week.hr")} value={formatNumber(w.resting_hr_avg, 0)} pct={changePct(w.resting_hr_avg, w.resting_hr_prev)} />}
        {w.workouts !== null && <Tile tone="workout" label={t("week.workouts")} value={String(w.workouts)} sub={t("week.minutes", { n: formatNumber(w.workout_minutes ?? 0, 0) })} />}
      </div>
    </Card>
  );
}
