import { ArrowRight } from "lucide-react";
import { useCallback, useEffect, useMemo, useState } from "react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router-dom";
import { AskCoachButton, GroupExplainer, MetricExplainer, TermExplainer } from "./Explain";
import { MetricDetail } from "./MetricDetail";
import { DeltaChip } from "./DeltaChip";
import { SidePanel, usePanels, type PanelState } from "./Panels";
import { CoachBody } from "./coach/CoachPanel";
import { Spinner } from "./ui";
import { formatValue } from "../lib/catalog";
import { inkColor } from "../lib/colors";
import { formatDay } from "../lib/format";
import { useCatalogMap, useSeries } from "../lib/queries";
import { denseSeries, daysBetween, fetchWindow, sparkStats, toneOfType } from "../lib/spark";

/** Rendert das aktuelle Fly-in (Messwert, Kategorie, Begriff oder Coach). */
export function PanelHost() {
  const { current: active, close, back, depth } = usePanels();
  const { t } = useTranslation();
  const { map, name } = useCatalogMap();
  // Beim Schliessen bleibt der zuletzt gezeigte Inhalt stehen, bis die Ausfahrt fertig ist.
  const [last, setLast] = useState<PanelState | null>(null);
  useEffect(() => { if (active) setLast(active); }, [active]);
  const exited = useCallback(() => setLast(null), []);
  const current = active ?? last;
  const closing = !active && !!last;
  if (!current) return null;
  const onBack = depth > 1 ? back : undefined;
  const exit = { closing, onExited: exited };
  switch (current.kind) {
    case "metric": {
      const spec = map.get(current.type);
      const tone = toneOfType(current.type, spec?.group);
      return (
        <SidePanel title={name(current.type)} eyebrow={spec ? t(`group.${spec.group}`, { defaultValue: spec.group }) : undefined}
          accent={inkColor(tone)} onClose={close} onBack={onBack} wide {...exit}
          footer={(
            <div className="flex flex-wrap items-center justify-between gap-2">
              <AskCoachButton context={{ metric: current.type, screen: "metric" }} prompt={t("coach.prompt.metric", { name: name(current.type) })} label={t("coach.askShort")} />
              <Link to={`/gesundheit/${encodeURIComponent(current.type)}`} onClick={close} className="hover-bg inline-flex min-h-11 items-center gap-2 rounded-full px-4 text-sm font-semibold">
                {t("panel.fullPage")}<ArrowRight className="size-4" aria-hidden />
              </Link>
            </div>
          )}>
          <MetricPanelBody type={current.type} />
        </SidePanel>
      );
    }
    case "group":
      return (
        <SidePanel title={t(`group.${current.group}`, { defaultValue: current.group })} eyebrow={t("explain.category")} accent={inkColor(current.group)}
          onClose={close} onBack={onBack} {...exit}
          footer={<AskCoachButton context={{ group: current.group, screen: "group" }} prompt={t("coach.prompt.group", { name: t(`group.${current.group}`, { defaultValue: current.group }) })} />}>
          <GroupExplainer group={current.group} />
        </SidePanel>
      );
    case "term":
      return (
        <SidePanel title={t(`glossary.term.${current.term}.title`, { defaultValue: current.term })} eyebrow={t("explain.term")} onClose={close} onBack={onBack} {...exit}
          footer={<AskCoachButton context={{ screen: "term" }} prompt={t("coach.prompt.term", { name: t(`glossary.term.${current.term}.title`, { defaultValue: current.term }) })} />}>
          <TermExplainer term={current.term} />
        </SidePanel>
      );
    case "coach":
      return (
        <SidePanel title={t("coach.name")} eyebrow={t("coach.eyebrow")} onClose={close} onBack={onBack} {...exit}>
          <CoachBody context={current.context} prompt={current.prompt} nonce={current.nonce} />
        </SidePanel>
      );
  }
}

/** Kopf mit aktuellem Wert und Abweichung, danach Verlauf, Kennzahlen und Erklärung. */
function MetricPanelBody({ type }: { type: string }) {
  const { t } = useTranslation();
  const { map } = useCatalogMap();
  const spec = map.get(type);
  const w = useMemo(() => fetchWindow("30d"), []);
  const q = useSeries(type, w.from, w.to, "day");
  const tone = toneOfType(type, spec?.group);
  const stats = useMemo(() => {
    if (!q.data) return null;
    const days = daysBetween(w.from, w.to);
    const values = denseSeries(q.data.points, spec, days);
    const s = sparkStats(values, spec?.aggregation === "sum");
    return { s, day: s.lastIdx >= 0 ? days[s.lastIdx] : null };
  }, [q.data, spec, w]);
  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-end gap-x-4 gap-y-2">
        {q.isPending ? <Spinner /> : stats?.s.last != null ? (
          <>
            <span className="stat-value text-7xl" style={{ color: inkColor(tone) }}>{formatValue(spec, type, stats.s.last)}</span>
            <span className="mb-1.5 flex flex-wrap items-center gap-2 text-sm text-[var(--muted)]">
              <DeltaChip pct={stats.s.pct} type={type} />
              <span>{stats.s.partial ? t("spark.partialToday") : stats.day ? formatDay(stats.day) : ""}</span>
            </span>
          </>
        ) : null}
      </div>
      <MetricDetail type={type} variant="panel" initialRange="90d" />
      <MetricExplainer type={type} />
    </div>
  );
}
