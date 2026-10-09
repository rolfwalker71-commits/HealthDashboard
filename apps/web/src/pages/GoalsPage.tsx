import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Pencil, Plus, Trash2, X } from "lucide-react";
import { useMemo, useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";
import { Chart } from "../components/Chart";
import { Check } from "../components/reports/Check";
import { GoalProgressBar } from "../components/reports/GoalProgressBar";
import { Button, Card, Empty, ErrorBox, Input, PageHeader, Select, Spinner } from "../components/ui";
import { api } from "../lib/api";
import { currentLang } from "../i18n";
import { formatDay, formatNumber } from "../lib/format";
import { GOALS_KEY, PROGRESS_KEY, unitLabel, useGoalProgress, type Comparison, type GoalPeriod, type GoalProgress } from "../lib/goals";
import { useGoalName } from "../lib/goalNames";
import { useCatalogMap, useTypesWithData } from "../lib/queries";
import type { VirtualSeries } from "../lib/types";

export function GoalsPage() {
  const { t } = useTranslation();
  const q = useGoalProgress();
  const [editing, setEditing] = useState<GoalProgress | "new" | null>(null);
  return (
    <div className="space-y-4">
      <PageHeader title={t("goals.title")} actions={<Button onClick={() => setEditing("new")}><Plus className="size-4" aria-hidden />{t("goals.add")}</Button>} />
      <p className="muted -mt-2 text-sm">{t("goals.intro")}</p>
      {q.isPending ? <Spinner /> : q.isError ? <ErrorBox error={q.error} /> : q.data.length === 0 ? <Empty>{t("goals.empty")}</Empty> : (
        <div className="grid gap-4 lg:grid-cols-2">{q.data.map((g) => <GoalCard key={g.id} goal={g} onEdit={() => setEditing(g)} />)}</div>
      )}
      {editing && <GoalDialog goal={editing === "new" ? null : editing} onClose={() => setEditing(null)} />}
    </div>
  );
}

function GoalCard({ goal: g, onEdit }: { goal: GoalProgress; onEdit: () => void }) {
  const { t } = useTranslation();
  const qc = useQueryClient();
  const goalName = useGoalName();
  const del = useMutation({
    mutationFn: () => api(`/goals/${g.id}`, { method: "DELETE" }),
    onSuccess: () => { void qc.invalidateQueries({ queryKey: GOALS_KEY }); },
  });
  const unit = unitLabel(g.unit);
  const fmt = (v: number | null) => (v === null ? "–" : `${formatNumber(v, Math.abs(v) >= 100 ? 0 : 1)}${unit ? ` ${unit}` : ""}`);
  const c = g.current;
  const name = goalName(g.metric);
  const option = useMemo(() => ({
    tooltip: { trigger: "axis", valueFormatter: (v: number | null) => (v === null || v === undefined ? "–" : `${formatNumber(v, 0)} %`) },
    xAxis: { type: "category", data: g.history.map((h) => formatDay(h.period_start).slice(0, 6)), axisLabel: { hideOverlap: true } },
    yAxis: { type: "value", max: 100, min: 0 },
    series: [{ type: "bar", data: g.history.map((h) => (h.has_data ? { value: h.progress_pct, itemStyle: { opacity: h.achieved ? 1 : 0.55 } } : null)) }],
  }), [g.history]);
  return (
    <Card className="space-y-3" aria-label={name}>
      <div className="flex items-start justify-between gap-2">
        <div><h2 className="font-medium">{name}</h2>
          <p className="muted text-xs">{t(`goals.period.${g.period}`)} · {t(g.comparison === "lte" ? "goals.targetMax" : "goals.targetMin", { target: fmt(g.target) })}{!g.enabled ? ` · ${t("goals.paused")}` : ""}</p></div>
        <div className="flex gap-1">
          <Button variant="ghost" className="!px-2" onClick={onEdit} aria-label={t("goals.edit", { name })}><Pencil className="size-4" aria-hidden /></Button>
          <Button variant="ghost" className="!px-2 text-red-600" aria-label={t("goals.remove", { name })}
            onClick={() => { if (confirm(t("goals.confirmDelete", { name }))) del.mutate(); }}><Trash2 className="size-4" aria-hidden /></Button>
        </div>
      </div>
      <div className="flex items-baseline justify-between gap-2">
        <div className="stat-value text-5xl text-[var(--tone,var(--accent))]">{fmt(c.value)}</div>
        <div className="text-sm">{c.has_data ? `${formatNumber(c.progress_pct, 0)} %` : t("goals.noData")}{c.achieved ? ` · ${t("goals.achieved")}` : ""}</div>
      </div>
      <GoalProgressBar pct={c.progress_pct} achieved={c.achieved} label={name} />
      <div>
        <h3 className="muted mb-1 text-xs font-medium">{t("goals.history")}</h3>
        {g.history.some((h) => h.has_data) ? <Chart option={option} height={140} ariaLabel={t("goals.historyLabel", { name })} /> : <p className="muted text-xs">{t("goals.noHistory")}</p>}
      </div>
      {del.isError && <ErrorBox error={del.error} />}
    </Card>
  );
}

function GoalDialog({ goal, onClose }: { goal: GoalProgress | null; onClose: () => void }) {
  const { t } = useTranslation();
  const qc = useQueryClient();
  const { map, name } = useCatalogMap();
  const types = useTypesWithData();
  const virt = useQuery({ queryKey: ["analysis", "catalog"], queryFn: () => api<VirtualSeries[]>("/analysis/catalog"), staleTime: Infinity });
  const lang = currentLang();
  const options = useMemo(() => [
    ...(types.data ?? []).filter((x) => { const s = map.get(x.type); return s && s.kind !== "workout" && ["sum", "avg", "latest"].includes(s.aggregation); })
      .map((x) => ({ id: x.type, label: name(x.type) })),
    ...(virt.data ?? []).map((v) => ({ id: v.id, label: `${v.name[lang]} (${t("goals.derived")})` })),
  ].sort((a, b) => a.label.localeCompare(b.label)), [types.data, virt.data, map, name, lang, t]);
  const [metric, setMetric] = useState(goal?.metric ?? "");
  const [period, setPeriod] = useState<GoalPeriod>(goal?.period ?? "day");
  const [comparison, setComparison] = useState<Comparison>(goal?.comparison ?? "gte");
  const [target, setTarget] = useState(goal ? String(goal.target) : "");
  const [enabled, setEnabled] = useState(goal?.enabled ?? true);
  const targetNum = Number(target.replace(",", "."));
  const valid = (goal ? true : !!(metric || options[0])) && Number.isFinite(targetNum) && targetNum > 0;
  const save = useMutation({
    mutationFn: () => goal
      ? api(`/goals/${goal.id}`, { method: "PUT", body: { period, target: targetNum, comparison, enabled } })
      : api("/goals", { body: { metric: metric || options[0]!.id, period, target: targetNum, comparison, enabled } }),
    onSuccess: () => { void qc.invalidateQueries({ queryKey: GOALS_KEY }); void qc.invalidateQueries({ queryKey: PROGRESS_KEY }); onClose(); },
  });
  const submit = (e: FormEvent) => { e.preventDefault(); if (valid) save.mutate(); };
  const title = goal ? t("goals.editTitle") : t("goals.add");

  return (
    <div role="dialog" aria-modal="true" aria-label={title} className="fixed inset-0 z-50 flex items-end justify-center bg-black/40 p-0 sm:items-center sm:p-4"
      onKeyDown={(e) => { if (e.key === "Escape") onClose(); }}>
      <Card className="max-h-[90vh] w-full max-w-md overflow-y-auto rounded-b-none sm:rounded-b-2xl">
        <form onSubmit={submit} className="space-y-4">
          <div className="flex items-center justify-between"><h2 className="text-lg font-semibold">{title}</h2>
            <button type="button" aria-label={t("common.close")} onClick={onClose} className="min-h-11 px-2"><X className="size-5" /></button></div>
          {!goal && (types.isPending || virt.isPending ? <Spinner /> : (
            <Select label={t("goals.metric")} value={metric || options[0]?.id || ""} onChange={(e) => setMetric(e.target.value)}>
              {options.map((o) => <option key={o.id} value={o.id}>{o.label}</option>)}
            </Select>
          ))}
          <Select label={t("goals.periodLabel")} value={period} onChange={(e) => setPeriod(e.target.value as GoalPeriod)}>
            {(["day", "week", "month"] as const).map((p) => <option key={p} value={p}>{t(`goals.period.${p}`)}</option>)}
          </Select>
          <Select label={t("goals.comparison")} value={comparison} onChange={(e) => setComparison(e.target.value as Comparison)}>
            <option value="gte">{t("goals.gte")}</option><option value="lte">{t("goals.lte")}</option>
          </Select>
          <Input label={t("goals.target")} inputMode="decimal" value={target} onChange={(e) => setTarget(e.target.value)} required />
          <Check label={t("goals.enabled")} checked={enabled} onChange={(e) => setEnabled(e.target.checked)} />
          {save.isError && <ErrorBox error={save.error} />}
          <div className="flex gap-2"><Button type="submit" disabled={!valid || save.isPending} className="flex-1">{t("common.save")}</Button>
            <Button type="button" variant="secondary" onClick={onClose}>{t("common.cancel")}</Button></div>
        </form>
      </Card>
    </div>
  );
}
