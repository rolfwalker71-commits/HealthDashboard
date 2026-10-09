import { useTranslation } from "react-i18next";
import { Link } from "react-router-dom";
import { GoalProgressBar } from "./GoalProgressBar";
import { Empty, ErrorBox, Select, Spinner } from "../ui";
import { formatNumber } from "../../lib/format";
import { useGoalProgress, useGoals, unitLabel } from "../../lib/goals";
import { useGoalName } from "../../lib/goalNames";

/** Dashboard-Baustein «Ziel» (Widget-Art `goal`, Konfiguration `goal_id`). */
export function GoalWidget({ goalId }: { goalId: string }) {
  const { t } = useTranslation();
  const q = useGoalProgress();
  const goalName = useGoalName();
  if (q.isPending) return <Spinner />;
  if (q.isError) return <ErrorBox error={q.error} />;
  const g = q.data.find((x) => x.id === goalId);
  if (!g) return <Empty>{t("goals.widgetMissing")}</Empty>;
  const c = g.current;
  const unit = unitLabel(g.unit);
  const fmt = (v: number | null) => (v === null ? "–" : `${formatNumber(v, Math.abs(v) >= 100 ? 0 : 1)}${unit ? ` ${unit}` : ""}`);
  return (
    <div className="mt-auto space-y-2">
      <div className="text-sm font-medium">{goalName(g.metric)} · {t(`goals.period.${g.period}`)}</div>
      <div className="stat-value text-5xl text-[var(--tone,var(--accent))]">{fmt(c.value)}</div>
      <GoalProgressBar pct={c.progress_pct} achieved={c.achieved} label={goalName(g.metric)} />
      <div className="muted flex justify-between text-xs">
        <span>{t(g.comparison === "lte" ? "goals.targetMax" : "goals.targetMin", { target: fmt(g.target) })}</span>
        <span>{c.has_data ? `${formatNumber(c.progress_pct, 0)} %` : t("goals.noData")}</span>
      </div>
      <Link to="/ziele" className="text-xs text-brand-700 underline dark:text-brand-300">{t("common.details")}</Link>
    </div>
  );
}

/** Auswahl eines Ziels im Dialog «Widget hinzufügen». */
export function GoalSelect({ value, onChange }: { value: string; onChange: (id: string) => void }) {
  const { t } = useTranslation();
  const q = useGoals();
  const goalName = useGoalName();
  if (q.isPending) return <Spinner />;
  if (q.isError) return <ErrorBox error={q.error} />;
  if (q.data.length === 0) return <Empty>{t("goals.widgetNone")} <Link to="/ziele" className="underline">{t("goals.title")}</Link></Empty>;
  return (
    <Select label={t("goals.pick")} value={value} onChange={(e) => onChange(e.target.value)}>
      <option value="">{t("goals.pickPlaceholder")}</option>
      {q.data.map((g) => <option key={g.id} value={g.id}>{goalName(g.metric)} · {t(`goals.period.${g.period}`)} · {formatNumber(g.target, 0)}</option>)}
    </Select>
  );
}
