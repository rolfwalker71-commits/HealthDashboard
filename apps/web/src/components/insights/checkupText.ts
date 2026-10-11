import type { TFunction } from "i18next";
import { unitLabel } from "../../lib/catalog";
import { formatNumber } from "../../lib/format";
import type { CheckupFinding } from "../../lib/insights";

type Ev = CheckupFinding["evidence"];

const num = (v: unknown, digits: number): string => (typeof v === "number" ? formatNumber(v, digits) : "–");
const signedPct = (v: unknown): string => (typeof v === "number" ? `${v > 0 ? "+" : v < 0 ? "−" : ""}${formatNumber(Math.abs(v), 1)} %` : "–");

/** Parameter für die festen Texte: Zahlen im Schweizer Format, Rest unverändert. */
function params(ev: Ev): Record<string, string> {
  const out: Record<string, string> = {};
  for (const [k, v] of Object.entries(ev)) {
    if (typeof v === "number") out[k] = formatNumber(v, Number.isInteger(v) ? 0 : 1);
    else if (typeof v === "string") out[k] = k === "unit" ? unitLabel(v) : v;
  }
  return out;
}

/** Ein Satz je Befund, aus festen Texten (de/en); die Zahlen stammen vom Server. `name` übersetzt Katalogkennungen. */
export function findingText(t: TFunction, f: CheckupFinding, name: (type: string) => string): string {
  const names = f.types.map(name).join(", ");
  if (f.id.startsWith("trend:")) {
    const e = f.evidence;
    return t("checkup.trend", {
      metric: names, recent: num(e.recent, 1), baseline: num(e.baseline, 1), delta: signedPct(e.delta_pct),
      days: num(e.window_days, 0), unit: typeof e.unit === "string" ? unitLabel(e.unit) : "",
    });
  }
  const key = f.id.replace(":", "_");
  return t(`checkup.item.${key}`, { ...params(f.evidence), metrics: names, defaultValue: names || f.id });
}
