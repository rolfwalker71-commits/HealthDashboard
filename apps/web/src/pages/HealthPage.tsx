import { ArrowLeft, Search } from "lucide-react";
import { useMemo, useState } from "react";
import { useTranslation } from "react-i18next";
import { Link, useParams } from "react-router-dom";
import { MetricChart, summarize } from "../components/MetricChart";
import { toneColor } from "../lib/colors";
import { Card, Empty, ErrorBox, PageHeader, Segmented, Select, Spinner } from "../components/ui";
import { GROUP_ORDER, defaultStat, type Stat } from "../lib/catalog";
import { useAuth } from "../lib/auth";
import { formatDateTime, formatNumber } from "../lib/format";
import { RANGES, defaultBucket, rangeToDates, type Bucket, type RangeKey } from "../lib/range";
import { useCatalogMap, useSeries, useTypesWithData } from "../lib/queries";
import type { CatalogType } from "../lib/types";

export function HealthListPage() {
  const { t } = useTranslation();
  const { map, name, isPending } = useCatalogMap();
  const types = useTypesWithData();
  const [q, setQ] = useState("");

  const groups = useMemo(() => {
    const out = new Map<string, { spec: CatalogType; count: number }[]>();
    for (const row of types.data ?? []) {
      const spec = map.get(row.type);
      if (!spec || spec.kind === "workout") continue;
      if (q && !name(spec.id).toLowerCase().includes(q.toLowerCase())) continue;
      (out.get(spec.group) ?? out.set(spec.group, []).get(spec.group)!).push({ spec, count: row.count });
    }
    return [...out.entries()].sort((a, b) => GROUP_ORDER.indexOf(a[0]) - GROUP_ORDER.indexOf(b[0]));
  }, [types.data, map, name, q]);

  if (isPending || types.isPending) return <Spinner />;
  if (types.isError) return <ErrorBox error={types.error} />;

  return (
    <div>
      <PageHeader title={t("nav.health")} />
      {(types.data?.length ?? 0) === 0 ? <Empty>{t("health.noData")}</Empty> : (
        <>
          <label className="relative mb-4 block">
            <Search className="pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2 muted" aria-hidden />
            <input type="search" value={q} onChange={(e) => setQ(e.target.value)} placeholder={t("health.search")} aria-label={t("health.search")}
              className="min-h-11 w-full rounded-md border bg-[var(--surface)] pl-9 pr-3" style={{ borderColor: "var(--border)" }} />
          </label>
          <Link to="/gesundheit/schlaf" className="surface hover-bg mb-4 flex min-h-14 items-center justify-between rounded-lg border-l-[3px] px-4" style={{ borderLeftColor: toneColor("sleep") }}><span className="font-medium">{t("sleep.title")}</span><span className="muted text-xs">{t("sleep.linkHint")}</span></Link>
          <div className="space-y-6">
            {groups.map(([group, items]) => (
              <section key={group} aria-labelledby={`g-${group}`}>
                <h2 id={`g-${group}`} className="mb-2 text-sm font-semibold uppercase tracking-wide" style={{ color: toneColor(group) }}>{t(`group.${group}`)}</h2>
                <ul className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
                  {items.sort((a, b) => name(a.spec.id).localeCompare(name(b.spec.id))).map(({ spec, count }) => (
                    <li key={spec.id}>
                      <Link to={`/gesundheit/${encodeURIComponent(spec.id)}`} className="surface hover-bg flex min-h-14 items-center justify-between rounded-lg border-l-[3px] px-4" style={{ borderLeftColor: toneColor(group) }}>
                        <span>{name(spec.id)}</span><span className="muted text-xs">{t("health.samples", { count: formatNumber(count, 0) })}</span>
                      </Link>
                    </li>
                  ))}
                </ul>
              </section>
            ))}
            {groups.length === 0 && <Empty>{t("health.noMatch")}</Empty>}
          </div>
        </>
      )}
    </div>
  );
}

export function HealthDetailPage() {
  const { t } = useTranslation();
  const { type = "" } = useParams();
  const { user } = useAuth();
  const { map, name } = useCatalogMap();
  const spec = map.get(type);
  const summary = useTypesWithData();
  const [range, setRange] = useState<RangeKey>("90d");
  const [bucketOverride, setBucket] = useState<Bucket | null>(null);
  const [statOverride, setStat] = useState<Stat | null>(null);
  const bucket = bucketOverride ?? defaultBucket(range);
  const stat = statOverride ?? defaultStat(spec);
  const { from, to } = rangeToDates(range);
  const q = useSeries(type, from, to, bucket);
  const info = summary.data?.find((x) => x.type === type);
  const sums = q.data ? summarize(q.data, spec, stat) : null;
  const isCategory = spec?.kind === "category";

  return (
    <div className="space-y-4" style={{ "--tone": toneColor(spec?.group) } as React.CSSProperties}>
      <Link to="/gesundheit" className="muted inline-flex min-h-9 items-center gap-1 text-sm"><ArrowLeft className="size-4" aria-hidden />{t("nav.health")}</Link>
      <PageHeader title={name(type)} />
      <div className="flex flex-wrap items-center gap-3">
        <Segmented label={t("dashboard.range")} value={range} onChange={(r) => { setRange(r); setBucket(null); }}
          options={RANGES.map((r) => ({ value: r, label: t(`range.${r}`) }))} />
        <Select aria-label={t("health.interval")} value={bucket} onChange={(e) => setBucket(e.target.value as Bucket)} className="!w-auto">
          {(["day", "week", "month", "year"] as Bucket[]).map((b) => <option key={b} value={b}>{t(`bucket.${b}`)}</option>)}
        </Select>
        {!isCategory && (
          <Select aria-label={t("health.statistic")} value={stat} onChange={(e) => setStat(e.target.value as Stat)} className="!w-auto">
            {(["avg", "sum", "min", "max"] as Stat[]).map((s) => <option key={s} value={s}>{t(`stat.${s}`)}</option>)}
          </Select>
        )}
      </div>
      <Card>
        {q.isPending ? <Spinner /> : q.isError ? <ErrorBox error={q.error} /> : q.data.points.length === 0 ? <Empty>{t("common.noData")}</Empty> : (
          <MetricChart series={q.data} type={spec} stat={isCategory ? "sum" : stat} kind={spec?.aggregation === "sum" && stat === "sum" ? "bar" : "line"} height={320} />
        )}
      </Card>
      {sums && sums.n > 0 && (
        <dl className="grid grid-cols-2 gap-3 sm:grid-cols-4">
          {([["min", sums.min], ["max", sums.max], ["avg", sums.avg], ["last", sums.last]] as const).map(([k, v]) => (
            <Card key={k} className="panel-tone"><dt className="muted text-xs">{t(`health.${k}`)}</dt><dd className="stat-value mt-1 text-4xl text-[var(--tone,var(--accent))]">{v}</dd></Card>
          ))}
        </dl>
      )}
      {info && (
        <p className="muted text-sm">
          {t("health.coverage", { count: formatNumber(info.count, 0), from: formatDateTime(info.first_at, user?.timezone), to: formatDateTime(info.last_at, user?.timezone) })}
          {" "}{t("health.missingNote")}
        </p>
      )}
    </div>
  );
}
