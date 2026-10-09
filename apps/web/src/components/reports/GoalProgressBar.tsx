import { useTranslation } from "react-i18next";

export function GoalProgressBar({ pct, achieved, label }: { pct: number; achieved: boolean; label: string }) {
  const { t } = useTranslation();
  return (
    <div>
      <div role="progressbar" aria-label={label} aria-valuemin={0} aria-valuemax={100} aria-valuenow={Math.round(pct)} aria-valuetext={`${Math.round(pct)} %`}
        className="h-3 w-full overflow-hidden rounded-full bg-black/10 dark:bg-white/15">
        <div className={`h-full rounded-full ${achieved ? "bg-brand-600" : "bg-brand-500/80"}`} style={{ width: `${Math.max(0, Math.min(100, pct))}%` }} />
      </div>
      <span className="sr-only">{achieved ? t("goals.achieved") : t("goals.notAchieved")}</span>
    </div>
  );
}
