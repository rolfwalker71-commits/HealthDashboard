import { ArrowLeft, Search } from "lucide-react";
import { useMemo, useState, type CSSProperties, type KeyboardEvent } from "react";
import { useTranslation } from "react-i18next";
import { Link, useParams } from "react-router-dom";
import { DeltaChip } from "../components/DeltaChip";
import { AskCoachButton, HelpButton, MetricExplainer, groupRank } from "../components/Explain";
import { MetricDetail } from "../components/MetricDetail";
import { OriginBadge, TypeOrigins } from "../components/OriginBadge";
import { usePanels } from "../components/Panels";
import { ScrubGroup, Sparkline, useScrub } from "../components/Sparkline";
import { MetricTile, Value, useMetricItems, type MetricItem } from "../components/MetricTile";
import { Empty, ErrorBox, PageHeader, Segmented, Spinner } from "../components/ui";
import { inkColor, solidColor } from "../lib/colors";
import { formatDay, formatNumber } from "../lib/format";
import { useCatalogMap, useTypesWithData } from "../lib/queries";
import { SPARK_RANGES, rankUnusual, type SparkRange } from "../lib/spark";

type Layout = "tiles" | "rows";
type Sort = "group" | "unusual";

function usePref<T extends string>(key: string, fallback: T, allowed: readonly T[]): [T, (v: T) => void] {
  const [v, setV] = useState<T>(() => {
    try { const s = localStorage.getItem(key) as T | null; return s && allowed.includes(s) ? s : fallback; } catch { return fallback; }
  });
  return [v, (n) => { setV(n); try { localStorage.setItem(key, n); } catch { /* privater Modus */ } }];
}

type Item = MetricItem;

const activate = (fn: () => void) => (e: KeyboardEvent) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); fn(); } };

function Row({ item, index, onOpen }: { item: Item; index: number; onOpen: () => void }) {
  const { t } = useTranslation();
  const s = useScrub(item.values);
  const shown = s.idx !== null ? item.values[s.idx] : item.stats.last;
  const when = s.idx !== null ? formatDay(item.days[s.idx]) : item.stats.partial ? t("spark.partialToday") : "";
  const color = inkColor(item.tone);
  return (
    <div role="button" tabIndex={0} onClick={onOpen} onKeyDown={activate(onOpen)} aria-label={t("health.open", { name: item.name })}
      className="panel hover-bg grid cursor-pointer grid-cols-[1fr_auto] items-center gap-x-5 gap-y-1 !rounded-[18px] px-5 py-3 md:grid-cols-[minmax(160px,230px)_minmax(150px,210px)_minmax(0,1fr)_110px]"
      style={{ "--ring": "var(--surface)" } as CSSProperties}>
      <div className="min-w-0">
        <span className="flex flex-wrap items-center gap-1.5 text-[15px] font-bold leading-tight">{item.name}<OriginBadge origins={item.origins} /></span>
        <span className="muted block text-xs tabular-nums">{when || t("health.samples", { count: formatNumber(item.count, 0) })}</span>
      </div>
      <div className="flex flex-col items-end gap-1 md:items-start" style={{ color }}>
        <Value item={item} v={shown} size="text-4xl" />
        <DeltaChip pct={item.stats.pct} type={item.id} />
      </div>
      <div className="col-span-2 md:col-span-1">
        <Sparkline values={item.values} color={color} band={item.stats.band} bars={item.spec.aggregation === "sum"} height={52}
          idx={s.idx} onFrac={s.set} delay={(index % 14) * 0.03} label={t("health.spark", { name: item.name })} />
      </div>
      <span className="muted hidden text-right text-xs md:block">{t("health.samples", { count: formatNumber(item.count, 0) })}</span>
    </div>
  );
}

export function HealthListPage() {
  const { t } = useTranslation();
  const { map, isPending } = useCatalogMap();
  const types = useTypesWithData();
  const { openMetric, openGroup, openTerm } = usePanels();
  const [q, setQ] = useState("");
  const [range, setRange] = usePref<SparkRange>("hd.health.range", "30d", SPARK_RANGES);
  const [layout, setLayout] = usePref<Layout>("hd.health.layout", "tiles", ["tiles", "rows"]);
  const [sort, setSort] = usePref<Sort>("hd.health.sort", "group", ["group", "unusual"]);

  const usable = useMemo(() => (types.data ?? []).filter((r) => { const s = map.get(r.type); return s && s.kind !== "workout"; }), [types.data, map]);
  const { items, pending: sparkPending, error: sparkError } = useMetricItems(usable.map((r) => ({ type: r.type, count: r.count })), range);

  const unusual = useMemo(() => rankUnusual(items.map((i) => ({ type: i.id, stats: i.stats }))), [items]);
  const needle = q.trim().toLowerCase();
  const visible = items.filter((i) => !needle || i.name.toLowerCase().includes(needle));
  const groups = useMemo(() => {
    const out = new Map<string, Item[]>();
    for (const i of visible) (out.get(i.spec.group) ?? out.set(i.spec.group, []).get(i.spec.group)!).push(i);
    return [...out.entries()].sort((a, b) => groupRank(a[0]) - groupRank(b[0]))
      .map(([g, list]) => [g, list.sort((a, b) => a.name.localeCompare(b.name, "de"))] as const);
  }, [visible]);
  const byUnusual = useMemo(() => [...visible].sort((a, b) => Math.abs(b.stats.z ?? -1) - Math.abs(a.stats.z ?? -1)), [visible]);

  if (isPending || types.isPending) return <Spinner />;
  if (types.isError) return <ErrorBox error={types.error} />;

  const renderList = (list: Item[]) => layout === "tiles"
    ? <ul className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3 2xl:grid-cols-4">{list.map((i, k) => <li key={i.id}><MetricTile item={i} index={k} onOpen={() => openMetric(i.id)} /></li>)}</ul>
    : <ScrubGroup className="space-y-2">{list.map((i, k) => <Row key={i.id} item={i} index={k} onOpen={() => openMetric(i.id)} />)}</ScrubGroup>;

  return (
    <div className="space-y-7">
      <PageHeader title={t("nav.health")} actions={<><TypeOrigins full /><AskCoachButton context={{ screen: "health" }} prompt={t("coach.prompt.health")} label={t("coach.askShort")} /></>} />
      {(types.data?.length ?? 0) === 0 ? <Empty>{t("health.noData")}</Empty> : (
        <>
          <div className="flex flex-wrap items-center gap-3">
            <label className="relative min-w-56 flex-1">
              <Search className="pointer-events-none absolute left-4 top-1/2 size-4 -translate-y-1/2 muted" aria-hidden />
              <input type="search" value={q} onChange={(e) => setQ(e.target.value)} placeholder={t("health.search")} aria-label={t("health.search")}
                className="min-h-11 w-full rounded-full border-0 bg-[var(--surface)] pl-11 pr-4 text-[15px]" />
            </label>
            <Segmented label={t("dashboard.range")} value={range} onChange={setRange} options={SPARK_RANGES.map((r) => ({ value: r, label: t(`range.${r}`) }))} />
            <Segmented label={t("health.layout")} value={layout} onChange={setLayout} options={[{ value: "tiles", label: t("health.layoutTiles") }, { value: "rows", label: t("health.layoutRows") }]} />
            <Segmented label={t("health.sort")} value={sort} onChange={setSort} options={[{ value: "group", label: t("health.sortGroup") }, { value: "unusual", label: t("health.sortUnusual") }]} />
          </div>

          <Link to="/gesundheit/schlaf" className="tile tile-pressable flex min-h-20 items-center justify-between gap-3" style={{ "--fill": solidColor("sleep") } as CSSProperties}>
            <span className="font-[family-name:var(--font-num)] text-4xl font-black uppercase leading-none">{t("sleep.title")}</span>
            <span className="tile-muted text-sm font-semibold">{t("sleep.linkHint")}</span>
          </Link>

          {sparkError && <ErrorBox error={sparkError} />}
          {unusual.length > 0 && !needle && (
            <section aria-labelledby="unusual-h" className="space-y-3">
              <div className="flex items-center gap-2">
                <h2 id="unusual-h" className="text-xs font-bold uppercase tracking-[.12em] muted">{t("health.unusual")}</h2>
                <HelpButton label={t("health.unusualHelp")} onClick={() => openTerm("delta")} />
              </div>
              <ul className="flex flex-wrap gap-3">
                {unusual.map((u) => {
                  const it = items.find((x) => x.id === u.type)!;
                  const fill = solidColor(it.tone);
                  return (
                    <li key={u.type}>
                      <button type="button" onClick={() => openMetric(u.type)} className="tile tile-pressable grid min-w-52 gap-1 !p-4" style={{ "--fill": fill } as CSSProperties}>
                        <span className="text-sm font-bold">{it.name}</span>
                        <span className="flex items-center justify-between gap-3">
                          <Value item={it} v={it.stats.last} size="text-4xl" />
                          <DeltaChip pct={u.pct} type={it.id} onColor />
                        </span>
                      </button>
                    </li>
                  );
                })}
              </ul>
            </section>
          )}

          {sparkPending && <Spinner />}
          {sort === "group" ? (
            <div className="space-y-9">
              {groups.map(([group, list]) => (
                <section key={group} aria-labelledby={`g-${group}`} className="space-y-3">
                  <div className="flex items-center gap-2">
                    <h2 id={`g-${group}`} className="text-sm font-bold uppercase tracking-[.12em]" style={{ color: inkColor(group) }}>{t(`group.${group}`, { defaultValue: group })}</h2>
                    <HelpButton label={t("health.groupHelp", { name: t(`group.${group}`, { defaultValue: group }) })} onClick={() => openGroup(group)} />
                    <span className="muted ml-auto text-xs">{t("health.metricCount", { count: list.length })}</span>
                  </div>
                  {renderList(list)}
                </section>
              ))}
              {groups.length === 0 && <Empty>{t("health.noMatch")}</Empty>}
            </div>
          ) : (
            byUnusual.length ? renderList(byUnusual) : <Empty>{t("health.noMatch")}</Empty>
          )}
        </>
      )}
    </div>
  );
}

export function HealthDetailPage() {
  const { t } = useTranslation();
  const { type = "" } = useParams();
  const { map, name } = useCatalogMap();
  const spec = map.get(type);
  const { openGroup } = usePanels();
  return (
    <div className="space-y-5">
      <Link to="/gesundheit" className="muted inline-flex min-h-9 items-center gap-1 text-sm font-semibold"><ArrowLeft className="size-4" aria-hidden />{t("nav.health")}</Link>
      <PageHeader title={name(type)} actions={
        <>
          {spec && <HelpButton label={t("health.groupHelp", { name: t(`group.${spec.group}`, { defaultValue: spec.group }) })} onClick={() => openGroup(spec.group)} />}
          <AskCoachButton context={{ metric: type, screen: "metric" }} prompt={t("coach.prompt.metric", { name: name(type) })} label={t("coach.askShort")} />
        </>
      } />
      <MetricDetail type={type} variant="page" />
      <MetricExplainer type={type} />
    </div>
  );
}
