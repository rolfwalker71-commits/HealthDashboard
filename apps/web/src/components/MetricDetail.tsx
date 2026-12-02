import { Download } from "lucide-react";
import { useMemo, useState } from "react";
import { useTranslation } from "react-i18next";
import { MetricChart, summarize } from "./MetricChart";
import { AnnotationsPanel } from "./insights/Annotations";
import { CalendarHeatmap } from "./insights/CalendarHeatmap";
import { OriginBadge } from "./OriginBadge";
import { Button, Empty, ErrorBox, Segmented, Select, Spinner } from "./ui";
import { defaultStat, displayValue, pointValue, type Stat } from "../lib/catalog";
import { downloadExport } from "../lib/download";
import { formatDateTime, formatNumber } from "../lib/format";
import { previousPeriod, useAnnotations } from "../lib/insights";
import { RANGES, defaultBucket, rangeToDates, type Bucket, type RangeKey } from "../lib/range";
import { useCatalogMap, useSeries, useTypesWithData } from "../lib/queries";
import { toneOfType } from "../lib/spark";
import { solidColor, toneColor } from "../lib/colors";
import { useAuth } from "../lib/auth";

/**
 * Verlauf, Kennzahlen und Jahresübersicht eines Messwerts. Wird auf der Detailseite und im Fly-in verwendet.
 * `panel`: kompakter, ohne Notizen (die gehören zur Seite).
 */
export function MetricDetail({ type, variant = "page", initialRange = "90d" }: { type: string; variant?: "page" | "panel"; initialRange?: RangeKey }) {
  const { t } = useTranslation();
  const { user } = useAuth();
  const { map } = useCatalogMap();
  const spec = map.get(type);
  const summary = useTypesWithData();
  const [range, setRange] = useState<RangeKey>(initialRange);
  const [bucketOverride, setBucket] = useState<Bucket | null>(null);
  const [statOverride, setStat] = useState<Stat | null>(null);
  const bucket = bucketOverride ?? defaultBucket(range);
  const stat = statOverride ?? defaultStat(spec);
  const { from, to } = rangeToDates(range);
  const q = useSeries(type, from, to, bucket);
  const [compare, setCompare] = useState(false);
  const [outliers, setOutliers] = useState(false);
  const prev = compare && from ? previousPeriod(from, to) : null;
  const pq = useSeries(prev ? type : "", prev?.from, prev?.to, bucket);
  const ann = useAnnotations(from, to);
  const yearFrom = rangeToDates("1y").from;
  const yearly = useSeries(type, yearFrom, to, "day");
  const tone = toneOfType(type, spec?.group);
  const heat = useMemo(() => {
    const out: Record<string, number> = {};
    for (const p of yearly.data?.points ?? []) {
      const v = pointValue(p, stat);
      if (v !== null) out[p.bucket] = displayValue(spec, type, v).value;
    }
    return out;
  }, [yearly.data, spec, type, stat]);
  const info = summary.data?.find((x) => x.type === type);
  const sums = q.data ? summarize(q.data, spec, stat) : null;
  const isCategory = spec?.kind === "category";
  const panel = variant === "panel";

  return (
    <div className="space-y-4" style={{ "--tone": toneColor(tone) } as React.CSSProperties}>
      <div className="flex flex-wrap items-center gap-2">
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
      <div className="flex flex-wrap items-center gap-x-4 gap-y-1">
        {range !== "all" && <label className="flex min-h-9 items-center gap-2 text-sm"><input type="checkbox" checked={compare} onChange={(e) => setCompare(e.target.checked)} className="size-4 accent-[var(--accent)]" />{t("cmp.vsPrev")}</label>}
        <label className="flex min-h-9 items-center gap-2 text-sm"><input type="checkbox" checked={outliers} onChange={(e) => setOutliers(e.target.checked)} className="size-4 accent-[var(--accent)]" />{t("band.outliersToggle")}</label>
        <Button variant="secondary" className="ml-auto" onClick={() => void downloadExport(`/analysis/export?types=${encodeURIComponent(type)}${from ? `&from=${from}` : ""}&to=${to}&bucket=${bucket}&format=csv`, "health-export.csv")}>
          <Download className="size-4" aria-hidden />{t("export.csv")}</Button>
      </div>
      <OriginBadge origins={q.data?.origins} full />
      <div className="rounded-[18px] p-3" style={{ background: "var(--surface-2)" }}>
        {q.isPending ? <Spinner /> : q.isError ? <ErrorBox error={q.error} /> : q.data.points.length === 0 ? <Empty>{t("common.noData")}</Empty> : (
          <MetricChart series={q.data} type={spec} stat={isCategory ? "sum" : stat} kind={spec?.aggregation === "sum" && stat === "sum" ? "bar" : "line"} height={panel ? 260 : 320}
            color={toneColor(tone)} compare={prev ? pq.data : undefined} compareShiftDays={prev?.shiftDays ?? 0} annotations={ann.data} outliers={outliers} />
        )}
      </div>
      {sums && sums.n > 0 && (
        <dl className={`grid gap-2 ${panel ? "grid-cols-2" : "grid-cols-2 sm:grid-cols-4"}`}>
          {([["min", sums.min], ["max", sums.max], ["avg", sums.avg], ["last", sums.last]] as const).map(([k, v]) => (
            <div key={k} className="tile !p-4" style={{ "--fill": solidColor(tone) } as React.CSSProperties}>
              <dt className="tile-muted text-xs font-semibold">{t(`health.${k}`)}</dt>
              <dd className="stat-value mt-1.5 text-4xl">{v}</dd>
            </div>
          ))}
        </dl>
      )}
      {Object.keys(heat).length > 0 && (
        <section className="space-y-2" aria-label={t("heat.title")}>
          <h3 className="panel-title">{t("heat.title")}</h3>
          <CalendarHeatmap values={heat} color={toneColor(tone)} unit={displayValue(spec, type, 1).unit} />
        </section>
      )}
      {!panel && <AnnotationsPanel />}
      {info && (
        <p className="muted text-sm">
          {t("health.coverage", { count: formatNumber(info.count, 0), from: formatDateTime(info.first_at, user?.timezone), to: formatDateTime(info.last_at, user?.timezone) })}
          {" "}{t("health.missingNote")}
        </p>
      )}
    </div>
  );
}
