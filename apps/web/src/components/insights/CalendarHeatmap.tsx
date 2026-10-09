import { useMemo, useState } from "react";
import { useTranslation } from "react-i18next";
import { formatDay, formatNumber } from "../../lib/format";

/** Kalender-Heatmap (Wochen als Spalten, Montag oben). Farbe = Anteil zwischen Minimum und Maximum der Reihe. Fehlende Tage bleiben leer. */
export function CalendarHeatmap({ values, color, unit = "", weeks = 53 }: { values: Record<string, number>; color: string; unit?: string; weeks?: number }) {
  const { t } = useTranslation();
  const [hover, setHover] = useState<string | null>(null);
  const { cols, min, max } = useMemo(() => {
    const end = new Date(); end.setHours(12, 0, 0, 0);
    const lastMonday = new Date(end); lastMonday.setDate(end.getDate() - ((end.getDay() + 6) % 7));
    const first = new Date(lastMonday); first.setDate(first.getDate() - (weeks - 1) * 7);
    const iso = (d: Date) => d.toLocaleDateString("sv-SE");
    const cols: { day: string; future: boolean }[][] = [];
    for (let w = 0; w < weeks; w++) {
      const col = [];
      for (let i = 0; i < 7; i++) { const d = new Date(first); d.setDate(first.getDate() + w * 7 + i); col.push({ day: iso(d), future: d > end }); }
      cols.push(col);
    }
    const vs = Object.values(values);
    return { cols, min: vs.length ? Math.min(...vs) : 0, max: vs.length ? Math.max(...vs) : 0 };
  }, [values, weeks]);
  const shade = (v: number) => (max === min ? 0.6 : 0.18 + 0.82 * ((v - min) / (max - min)));
  const cur = hover && values[hover] !== undefined ? t("heat.day", { date: formatDay(hover), value: `${formatNumber(values[hover], values[hover] >= 100 ? 0 : 1)} ${unit}`.trim() }) : hover ? `${formatDay(hover)}: ${t("heat.none")}` : " ";
  return (
    <div>
      <div className="overflow-x-auto pb-1" role="img" aria-label={t("heat.aria")}>
        <div className="flex gap-[3px]" style={{ minWidth: weeks * 14 }}>
          {cols.map((col, i) => (
            <div key={i} className="flex flex-col gap-[3px]">
              {col.map((c) => {
                const v = values[c.day];
                return <div key={c.day} onMouseEnter={() => setHover(c.day)} onMouseLeave={() => setHover(null)}
                  className="size-[11px] rounded-[3px]"
                  style={{ visibility: c.future ? "hidden" : "visible", background: v === undefined ? "var(--grid)" : color, opacity: v === undefined ? 1 : shade(v), outline: hover === c.day ? "1.5px solid var(--text)" : undefined }} />;
              })}
            </div>
          ))}
        </div>
      </div>
      <div className="mt-2 flex items-center justify-between text-xs">
        <span className="muted min-h-4">{cur}</span>
        <span className="muted flex items-center gap-1.5">{t("heat.less")}
          {[0.18, 0.4, 0.62, 0.84, 1].map((o) => <span key={o} className="inline-block size-[11px] rounded-[3px]" style={{ background: color, opacity: o }} />)}
          {t("heat.more")}</span>
      </div>
    </div>
  );
}
