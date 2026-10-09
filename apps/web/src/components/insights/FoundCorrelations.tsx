import { useQuery } from "@tanstack/react-query";
import { useMemo, useState } from "react";
import { useTranslation } from "react-i18next";
import { Chart } from "../Chart";
import { Button, Card, Empty, Spinner } from "../ui";
import { api } from "../../lib/api";
import { currentLang } from "../../i18n";
import { formatNumber } from "../../lib/format";
import { toneColor } from "../../lib/colors";
import { useCorrelationScan, type CorrelationItem } from "../../lib/insights";
import { useCatalogMap } from "../../lib/queries";
import type { Correlation, VirtualSeries } from "../../lib/types";

function useNamer() {
  const { name } = useCatalogMap();
  const virt = useQuery({ queryKey: ["analysis", "catalog"], queryFn: () => api<VirtualSeries[]>("/analysis/catalog"), staleTime: Infinity });
  const lang = currentLang();
  return (id: string) => virt.data?.find((v) => v.id === id)?.name[lang] ?? name(id);
}

function Detail({ item, label }: { item: CorrelationItem; label: (id: string) => string }) {
  const q = useQuery({
    queryKey: ["analysis", "corr-detail", item.a, item.b, item.lag],
    queryFn: () => api<Correlation>(`/analysis/correlation?a=${encodeURIComponent(item.a)}&b=${encodeURIComponent(item.b)}&lag=${item.lag}&bucket=day`),
  });
  const option = useMemo(() => q.data?.points ? ({
    tooltip: { trigger: "item" }, xAxis: { type: "value", scale: true, name: label(item.a) }, yAxis: { type: "value", scale: true, name: label(item.b) },
    series: [{ type: "scatter", symbolSize: 7, itemStyle: { color: toneColor("analysis"), opacity: 0.8 }, data: q.data.points.map((p) => [p.x, p.y]) }],
  }) : null, [q.data, item, label]);
  const { t } = useTranslation();
  if (q.isPending) return <Spinner />;
  if (!option) return null;
  return <Chart option={option} height={230} ariaLabel={t("corr.title")} />;
}

/** Automatisch gefundene Zusammenhänge der letzten 90 Tage. Ein Zusammenhang beweist nie eine Ursache. */
export function FoundCorrelations() {
  const { t } = useTranslation();
  const q = useCorrelationScan();
  const label = useNamer();
  const [open, setOpen] = useState<string | null>(null);
  if (q.isError) return null;
  return (
    <Card className="space-y-3">
      <h2 className="panel-title">{t("found.title")}</h2>
      <p className="muted text-xs">{t("found.hint")}</p>
      {q.isPending ? <Spinner /> : q.data.items.length === 0 ? <Empty>{t("found.none")}</Empty> : (
        <ul className="space-y-2">
          {q.data.items.map((it) => {
            const key = `${it.a}|${it.b}|${it.lag}`;
            const pos = it.r > 0;
            return (
              <li key={key} className="rounded-md border p-3" style={{ borderColor: "var(--border)", borderLeft: `3px solid ${pos ? toneColor("activity") : toneColor("heart")}` }}>
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <div className="text-sm font-medium">{label(it.a)} <span className="muted">↔</span> {label(it.b)}</div>
                    <div className="muted text-xs">{it.lag ? t("found.next") : t("found.same")} · {pos ? t("found.positive") : t("found.negative")} · {t("found.stat", { r: formatNumber(it.r, 2), n: it.n })}</div>
                  </div>
                  <Button variant="secondary" className="min-h-8 !px-3 text-xs" aria-expanded={open === key} onClick={() => setOpen(open === key ? null : key)}>{open === key ? t("found.hide") : t("found.show")}</Button>
                </div>
                {open === key && <div className="mt-2"><Detail item={it} label={label} /></div>}
              </li>
            );
          })}
        </ul>
      )}
    </Card>
  );
}
