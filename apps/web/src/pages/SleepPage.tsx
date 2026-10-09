import { useQuery } from "@tanstack/react-query";
import { ArrowLeft } from "lucide-react";
import { useMemo, useState } from "react";
import { useTranslation } from "react-i18next";
import { Link, useParams } from "react-router-dom";
import { Chart } from "../components/Chart";
import { Card, Empty, ErrorBox, PageHeader, Segmented, Spinner } from "../components/ui";
import { api } from "../lib/api";
import { useAuth } from "../lib/auth";
import { formatDate, formatDay, formatDuration, formatNumber, formatTime, isoDay } from "../lib/format";
import type { SleepNight, SleepOverview } from "../lib/types";

const STAGE = { deep: "#4338ca", core: "#6366f1", rem: "#a855f7", awake: "#f59e0b" };
type Span = "7" | "30" | "90";

function useNights(days: number) {
  const to = new Date(), from = new Date();
  from.setDate(to.getDate() - days + 1);
  return useQuery({ queryKey: ["sleep", days], queryFn: () => api<SleepOverview>(`/sleep/nights?from=${isoDay(from)}&to=${isoDay(to)}`) });
}

export function SleepPage() {
  const { t } = useTranslation();
  const [span, setSpan] = useState<Span>("30");
  const q = useNights(Number(span));
  const option = useMemo(() => {
    const ns = q.data?.nights ?? [];
    const h = (s: number) => Math.round((s / 3600) * 100) / 100;
    const bar = (name: string, key: keyof SleepNight, color: string) => ({ name, type: "bar", stack: "s", color, data: ns.map((n) => [n.date, h(n[key] as number)]) });
    return {
      legend: { top: 0, textStyle: { color: "#93a3b8" } },
      tooltip: { trigger: "axis", valueFormatter: (v: number) => `${formatNumber(Number(v), 1)} h` },
      xAxis: { type: "time" }, yAxis: { type: "value", name: "h" },
      series: [bar(t("sleep.deep"), "deep_s", STAGE.deep), bar(t("sleep.core"), "core_s", STAGE.core), bar(t("sleep.rem"), "rem_s", STAGE.rem),
        bar(t("sleep.unspecified"), "unspecified_s", "#94a3b8"), bar(t("sleep.awake"), "awake_s", STAGE.awake)],
    };
  }, [q.data, t]);

  return (
    <div className="space-y-4">
      <Link to="/gesundheit" className="muted inline-flex min-h-9 items-center gap-1 text-sm"><ArrowLeft className="size-4" aria-hidden />{t("nav.health")}</Link>
      <PageHeader title={t("sleep.title")} actions={<Segmented label={t("dashboard.range")} value={span} onChange={setSpan} options={[{ value: "7", label: t("range.7d") }, { value: "30", label: t("range.30d") }, { value: "90", label: t("range.90d") }]} />} />
      {q.isPending ? <Spinner /> : q.isError ? <ErrorBox error={q.error} /> : q.data.nights.length === 0 ? <Empty>{t("sleep.none")}</Empty> : (
        <>
          <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
            <Card className="panel-tone"><div className="muted text-xs">{t("sleep.avgAsleep")}</div><div className="stat-value text-4xl text-[var(--tone,var(--accent))]">{q.data.summary.avg_asleep_s ? formatDuration(q.data.summary.avg_asleep_s) : "–"}</div></Card>
            <Card className="panel-tone"><div className="muted text-xs">{t("sleep.efficiency")}</div><div className="stat-value text-4xl text-[var(--tone,var(--accent))]">{q.data.summary.avg_efficiency ? `${formatNumber(q.data.summary.avg_efficiency * 100, 0)} %` : "–"}</div></Card>
            <Card className="panel-tone"><div className="muted text-xs">{t("sleep.regularity")}</div><div className="stat-value text-4xl text-[var(--tone,var(--accent))]">{q.data.regularity.score != null ? `${formatNumber(q.data.regularity.score, 0)} / 100` : "–"}</div>
              <div className="muted text-xs">{q.data.regularity.score != null ? t("sleep.regularityDetail", { bed: formatNumber(q.data.regularity.bedtime_sd_min ?? 0, 0), wake: formatNumber(q.data.regularity.wake_sd_min ?? 0, 0) }) : t("sleep.regularityNeed")}</div></Card>
            <Card className="panel-tone"><div className="muted text-xs">{t("sleep.nights")}</div><div className="stat-value text-4xl text-[var(--tone,var(--accent))]">{q.data.summary.nights}</div></Card>
          </div>
          <Card><Chart option={option} height={300} ariaLabel={t("sleep.chartLabel")} /></Card>
          <ul className="space-y-2">
            {[...q.data.nights].reverse().map((n) => <NightRow key={n.date} n={n} />)}
          </ul>
          <p className="muted text-xs">{t("sleep.note")}</p>
        </>
      )}
    </div>
  );
}

function NightRow({ n }: { n: SleepNight }) {
  const { t } = useTranslation();
  const { user } = useAuth();
  return (
    <li><Link to={`/gesundheit/schlaf/${n.date}`} className="surface flex items-center justify-between gap-3 rounded-lg p-3">
      <div><div className="font-medium">{formatDay(n.date)}</div><div className="muted text-xs">{n.sleep_start && n.wake ? `${formatTime(n.sleep_start, user?.timezone)} – ${formatTime(n.wake, user?.timezone)}` : "–"}</div></div>
      <div className="text-right text-sm"><div className="font-medium">{formatDuration(n.asleep_s)}</div><div className="muted text-xs">{n.efficiency ? t("sleep.eff", { v: formatNumber(n.efficiency * 100, 0) }) : ""}{n.nap_s > 0 ? ` · ${t("sleep.nap", { v: formatDuration(n.nap_s) })}` : ""}</div></div>
    </Link></li>
  );
}

export function SleepNightPage() {
  const { t } = useTranslation();
  const { day = "" } = useParams();
  const { user } = useAuth();
  const q = useQuery({ queryKey: ["sleep", "night", day], queryFn: () => api<SleepNight>(`/sleep/nights/${day}`) });
  const option = useMemo(() => {
    const segs = q.data?.segments ?? [];
    const order = [2, 5, 3, 1, 4, 0]; // oben wach, unten tief
    const names: Record<number, string> = { 0: t("sleep.inBed"), 1: t("sleep.unspecified"), 2: t("sleep.awake"), 3: t("sleep.core"), 4: t("sleep.deep"), 5: t("sleep.rem") };
    const colors: Record<number, string> = { 0: "#cbd5e1", 1: "#94a3b8", 2: STAGE.awake, 3: STAGE.core, 4: STAGE.deep, 5: STAGE.rem };
    const stages = order.filter((s) => segs.some((x) => x.stage === s));
    return {
      tooltip: { trigger: "item", formatter: (p: { data: { value: [number, number, number, number] } }) => `${names[stages[p.data.value[0]] ?? 0]}<br/>${formatTime(new Date(p.data.value[1]), user?.timezone)}–${formatTime(new Date(p.data.value[2]), user?.timezone)}` },
      xAxis: { type: "time", axisLabel: { formatter: (v: number) => formatTime(new Date(v), user?.timezone) } },
      yAxis: { type: "category", data: stages.map((s) => names[s]), inverse: false },
      series: [{ type: "custom", renderItem: (_p: unknown, api: { value: (i: number) => number; coord: (v: [number, number]) => [number, number]; size: (v: [number, number]) => [number, number] }) => {
        const idx = api.value(0), start = api.coord([api.value(1), idx]), end = api.coord([api.value(2), idx]), h = api.size([0, 1])[1] * 0.6;
        return { type: "rect", shape: { x: start[0], y: start[1] - h / 2, width: Math.max(1, end[0] - start[0]), height: h }, style: { fill: colors[stages[idx]] } };
      }, encode: { x: [1, 2], y: 0 }, data: segs.map((s) => ({ value: [stages.indexOf(s.stage), new Date(s.start).getTime(), new Date(s.end).getTime(), s.stage] })) }],
    };
  }, [q.data, t, user?.timezone]);
  if (q.isPending) return <Spinner />;
  if (q.isError) return <ErrorBox error={q.error} />;
  const n = q.data;
  const rows: [string, string][] = [
    [t("sleep.asleep"), formatDuration(n.asleep_s)], [t("sleep.inBed"), formatDuration(n.in_bed_s)], [t("sleep.deep"), formatDuration(n.deep_s)],
    [t("sleep.rem"), formatDuration(n.rem_s)], [t("sleep.core"), formatDuration(n.core_s)], [t("sleep.awake"), formatDuration(n.awake_s)],
    [t("sleep.efficiency"), n.efficiency ? `${formatNumber(n.efficiency * 100, 0)} %` : "–"], [t("sleep.avgHr"), n.avg_hr ? `${Math.round(n.avg_hr)} /min` : "–"],
    [t("sleep.minHr"), n.min_hr ? `${Math.round(n.min_hr)} /min` : "–"], [t("sleep.resp"), n.resp_rate ? `${formatNumber(n.resp_rate, 1)} /min` : "–"],
    [t("sleep.wrist"), n.wrist_temp ? `${formatNumber(n.wrist_temp, 1)} °C` : "–"],
  ];
  return (
    <div className="space-y-4">
      <Link to="/gesundheit/schlaf" className="muted inline-flex min-h-9 items-center gap-1 text-sm"><ArrowLeft className="size-4" aria-hidden />{t("sleep.title")}</Link>
      <PageHeader title={`${t("sleep.night")} ${formatDate(`${day}T12:00:00`, user?.timezone)}`} />
      <p className="muted -mt-3 text-sm">{t("sleep.source", { source: n.source ?? "–" })}</p>
      <dl className="grid grid-cols-2 gap-3 sm:grid-cols-4">{rows.map(([k, v]) => <Card key={k} className="panel-tone"><dt className="muted text-xs">{k}</dt><dd className="stat-value mt-1 text-4xl text-[var(--tone,var(--accent))]">{v}</dd></Card>)}</dl>
      <Card><h2 className="mb-2 font-medium">{t("sleep.stages")}</h2><Chart option={option} height={240} ariaLabel={t("sleep.stages")} /></Card>
    </div>
  );
}
