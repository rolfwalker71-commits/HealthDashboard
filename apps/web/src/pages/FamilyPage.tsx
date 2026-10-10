import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Eye } from "lucide-react";
import { useTranslation } from "react-i18next";
import { useNavigate } from "react-router-dom";
import { ScoreRing, levelKey, scoreColor } from "../components/insights/FormScore";
import { Button, Card, Empty, PageHeader, Spinner } from "../components/ui";
import { api, setViewAs } from "../lib/api";
import { formatNumber } from "../lib/format";
import { inkColor, toneColor } from "../lib/colors";
import type { DailyForm, WeeklySummary } from "../lib/insights";

interface Shared { owner: { id: string; display_name: string }; categories: string[] }
const KEEP = new Set(["catalog", "config", "dashboards", "devices", "sessions", "admin", "sync", "sharing"]);

function Person({ s }: { s: Shared }) {
  const { t } = useTranslation();
  const qc = useQueryClient();
  const nav = useNavigate();
  const owner = encodeURIComponent(s.owner.id);
  const form = useQuery({ queryKey: ["family", "form", s.owner.id], queryFn: () => api<DailyForm>(`/insights/daily-form?owner=${owner}`), retry: false });
  const week = useQuery({ queryKey: ["family", "week", s.owner.id], queryFn: () => api<WeeklySummary>(`/insights/weekly-summary?owner=${owner}`), retry: false });
  const open = () => {
    setViewAs(s.owner.id);
    qc.removeQueries({ predicate: (q) => !KEEP.has(String(q.queryKey[0])) });
    void qc.invalidateQueries();
    nav("/");
  };
  const score = form.data?.score ?? null;
  const w = week.data;
  return (
    <Card className="panel-tone space-y-3" style={{ "--tone": score !== null ? scoreColor(score) : toneColor("accent") } as React.CSSProperties}>
      <div className="flex items-center justify-between gap-2">
        <h2 className="text-base font-semibold">{s.owner.display_name}</h2>
        <Button variant="secondary" className="min-h-8 !px-3 text-xs" onClick={open}><Eye className="size-4" aria-hidden />{t("family.open")}</Button>
      </div>
      {form.isPending || week.isPending ? <Spinner /> : (
        <div className="flex flex-wrap items-center gap-5">
          {score !== null && <div className="text-center"><ScoreRing score={score} size={96} /><div className="muted text-xs">{t("family.form")} · {t(`form.level.${levelKey(score)}`)}</div></div>}
          <dl className="grid flex-1 grid-cols-3 gap-3 text-center">
            {w?.steps_avg != null && <div><dt className="muted text-[11px]">{t("week.steps")}</dt><dd className="stat-value text-3xl" style={{ color: inkColor("activity") }}>{formatNumber(w.steps_avg, 0)}</dd></div>}
            {w?.sleep_avg_h != null && <div><dt className="muted text-[11px]">{t("week.sleep")}</dt><dd className="stat-value text-3xl" style={{ color: inkColor("sleep") }}>{Math.floor(w.sleep_avg_h)}:{String(Math.round((w.sleep_avg_h % 1) * 60)).padStart(2, "0")}</dd></div>}
            {w?.resting_hr_avg != null && <div><dt className="muted text-[11px]">{t("week.hr")}</dt><dd className="stat-value text-3xl" style={{ color: inkColor("heart") }}>{formatNumber(w.resting_hr_avg, 0)}</dd></div>}
          </dl>
          {score === null && !w?.steps_avg && !w?.sleep_avg_h && !w?.resting_hr_avg && <p className="muted text-sm">{form.isError && week.isError ? t("family.noAccess") : t("family.noData")}</p>}
        </div>
      )}
      <p className="muted text-[11px]">{s.categories.map((c) => (c === "gps" ? t("sharing.gps") : t(`group.${c}`))).join(", ")}</p>
    </Card>
  );
}

export function FamilyPage() {
  const { t } = useTranslation();
  const q = useQuery({ queryKey: ["sharing", "with-me"], queryFn: () => api<Shared[]>("/sharing/shared-with-me") });
  return (
    <div className="space-y-4">
      <PageHeader title={t("family.title")} />
      <p className="muted text-sm">{t("family.intro")}</p>
      {q.isPending ? <Spinner /> : (q.data ?? []).length === 0 ? <Empty>{t("family.none")}</Empty> : (
        <div className="grid gap-3 lg:grid-cols-2">{q.data!.map((s) => <Person key={s.owner.id} s={s} />)}</div>
      )}
    </div>
  );
}
