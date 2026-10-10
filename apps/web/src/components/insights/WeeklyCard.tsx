import { useTranslation } from "react-i18next";
import { changePct, useWeeklySummary } from "../../lib/insights";
import { formatDay, formatNumber } from "../../lib/format";
import { DeltaChip } from "../DeltaChip";

function Stat({ label, value, sub, pct }: { label: string; value: string; sub?: string; pct?: number | null }) {
  const { t } = useTranslation();
  return (
    <div className="min-w-0">
      <div className="tile-muted text-xs font-semibold">{label}</div>
      <div className="stat-value mt-1 text-5xl">{value}</div>
      <div className="mt-1 flex items-center gap-1 text-xs">
        {pct != null ? <DeltaChip pct={pct} onColor label={t("week.toPrevWeek")} /> : <span className="tile-muted">{sub ?? ""}</span>}
      </div>
    </div>
  );
}

/** Wochenrückblick als dunkles Farbfeld. */
export function WeeklyCard({ className = "" }: { className?: string }) {
  const { t } = useTranslation();
  const q = useWeeklySummary();
  if (q.isError || q.isPending) return null;
  const w = q.data;
  if (w.steps_avg === null && w.sleep_avg_h === null && w.resting_hr_avg === null && !w.workouts) return null;
  const h = w.sleep_avg_h;
  return (
    <section className={`tile flex flex-col gap-4 ${className}`} aria-label={t("week.title")}>
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 className="text-base font-bold">{t("week.title")}</h2>
        <span className="tile-muted text-xs">{t("week.range", { from: formatDay(w.week_start), to: formatDay(w.week_end) })}</span>
      </div>
      <div className="grid grid-cols-2 gap-x-5 gap-y-4 lg:grid-cols-4">
        {w.steps_avg !== null && <Stat label={t("week.steps")} value={formatNumber(w.steps_avg, 0)} pct={changePct(w.steps_avg, w.steps_prev_avg)} />}
        {h !== null && <Stat label={t("week.sleep")} value={`${Math.floor(h)}:${String(Math.round((h % 1) * 60)).padStart(2, "0")}`} sub="h:min" />}
        {w.resting_hr_avg !== null && <Stat label={t("week.hr")} value={formatNumber(w.resting_hr_avg, 0)} pct={changePct(w.resting_hr_avg, w.resting_hr_prev)} />}
        {w.workouts !== null && <Stat label={t("week.workouts")} value={String(w.workouts)} sub={t("week.minutes", { n: formatNumber(w.workout_minutes ?? 0, 0) })} />}
      </div>
    </section>
  );
}
