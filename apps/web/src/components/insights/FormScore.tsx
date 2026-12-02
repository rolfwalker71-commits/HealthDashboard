import { TypeOrigins } from "../OriginBadge";
import { useTranslation } from "react-i18next";
import { useDailyForm, type FormComponent } from "../../lib/insights";
import { formatNumber } from "../../lib/format";
import { DeltaChip } from "../DeltaChip";
import { HelpButton } from "../Explain";
import { usePanels } from "../Panels";

const UNIT: Record<FormComponent["key"], string> = { resting_hr: "/min", hrv: "ms", sleep: "h", steps: "" };

/** Farbfeld der Tagesform: tief = Orange, wie üblich = Schiefer, gut = Grün (weisse Schrift, Kontrast >= 4.5:1). */
export function scoreFill(score: number): string {
  return score < 40 ? "#b4440e" : score <= 60 ? "#3d4a63" : score <= 75 ? "#0a7a50" : "#066a45";
}
/** Kompatibel zu früheren Verwendungen (Textfarbe auf hellem Grund). */
export function scoreColor(score: number): string {
  const dark = document.documentElement.classList.contains("dark");
  return score < 35 ? (dark ? "#ff6b7a" : "#e5484d") : score < 45 ? (dark ? "#ff9f5a" : "#d9731a") : score <= 60 ? (dark ? "#f5c04d" : "#c99400") : (dark ? "#3fcf8e" : "#12a06a");
}
export const levelKey = (s: number) => (s < 40 ? "low" : s <= 60 ? "mid" : s <= 75 ? "good" : "high");

/** Welche Einzelwerte ziehen die Form nach unten bzw. heben sie (Einzelwert-Score unter 40 bzw. über 60). */
export function formDrivers(components: Pick<FormComponent, "key" | "score">[]) {
  const sorted = [...components].sort((a, b) => a.score - b.score);
  return { down: sorted.filter((c) => c.score < 40).slice(0, 2).map((c) => c.key), up: [...sorted].reverse().filter((c) => c.score > 60).slice(0, 2).map((c) => c.key) };
}

export function ScoreRing({ score, size = 132 }: { score: number; size?: number }) {
  const r = (size - 14) / 2, c = 2 * Math.PI * r;
  return (
    <svg width={size} height={size} viewBox={`0 0 ${size} ${size}`} role="img" aria-label={`${score} / 100`}>
      <circle cx={size / 2} cy={size / 2} r={r} fill="none" stroke="rgba(255,255,255,.25)" strokeWidth={10} />
      <circle cx={size / 2} cy={size / 2} r={r} fill="none" stroke="#fff" strokeWidth={10} strokeLinecap="round"
        strokeDasharray={`${(c * score) / 100} ${c}`} transform={`rotate(-90 ${size / 2} ${size / 2})`} style={{ transition: "stroke-dasharray .8s ease" }} />
    </svg>
  );
}

export function FormScore({ className = "" }: { className?: string }) {
  const { t } = useTranslation();
  const q = useDailyForm();
  const { openTerm, openMetric } = usePanels();
  if (q.isError) return null; // Server ohne diese Funktion oder keine Freigabe: still ausblenden
  if (q.isPending) return <div className={`tile min-h-72 animate-pulse ${className}`} aria-hidden />;
  const d = q.data;
  const diff = d.score !== null && d.previous_score !== null ? d.score - d.previous_score : null;
  const fill = d.score !== null ? scoreFill(d.score) : "#3d4a63";
  const drivers = formDrivers(d.components);
  const names = (keys: string[]) => keys.map((k) => t(`form.c.${k}`)).join(` ${t("form.and")} `);
  return (
    <section className={`tile flex flex-col gap-4 ${className}`} style={{ "--fill": fill } as React.CSSProperties} aria-label={t("form.title")}>
      <div className="flex items-center justify-between gap-2">
        <h2 className="text-base font-bold">{t("form.title")}</h2>
        <HelpButton label={t("form.help")} onClick={() => openTerm("dailyForm")} onColor />
      </div>
      {d.score === null ? <p className="tile-muted text-sm">{t("form.noData")}</p> : (
        <>
          <div className="flex flex-wrap items-end gap-x-6 gap-y-1">
            <span role="img" className="stat-value text-[8.5rem] leading-[.8] sm:text-[11rem]" aria-label={`${d.score} / 100`}>{d.score}</span>
            <div className="pb-2">
              <div className="text-2xl font-bold">{t(`form.level.${levelKey(d.score)}`)}</div>
              <div className="tile-muted text-sm">{diff === null ? "" : diff === 0 ? t("form.same") : t("form.vsYesterday", { delta: `${diff > 0 ? "+" : "−"}${Math.abs(diff)}` })}</div>
            </div>
          </div>
          <p className="max-w-[46ch] text-[15px] font-medium leading-snug">
            {drivers.down.length > 0 ? t("form.story.down", { names: names(drivers.down) }) : drivers.up.length === 0 ? t("form.story.even") : ""}
            {drivers.up.length > 0 && ` ${t("form.story.up", { names: names(drivers.up) })}`}
          </p>
          <ul className="mt-auto grid grid-cols-2 gap-2">
            {d.components.map((c) => (
              <li key={c.key}>
                <button type="button" onClick={() => openMetric(c.type)} className="block w-full rounded-2xl p-3 text-left transition hover:bg-white/25" style={{ background: "rgba(255,255,255,.15)" }}>
                  <span className="tile-muted flex flex-wrap items-center justify-between gap-1 text-xs font-semibold">{t(`form.c.${c.key}`)}<TypeOrigins types={[c.type]} /></span>
                  <span className="mt-0.5 flex items-baseline justify-between gap-2">
                    <span className="stat-value text-3xl">{formatNumber(c.value, c.key === "steps" ? 0 : 1)}<span className="ml-1 text-xs font-semibold opacity-80">{UNIT[c.key]}</span></span>
                    <DeltaChip pct={c.delta_pct} onColor />
                  </span>
                </button>
              </li>
            ))}
          </ul>
        </>
      )}
      {d.signals.length > 0 && (
        <ul className="flex flex-wrap gap-2" aria-label={t("form.signals")}>
          {d.signals.map((s) => (
            <li key={s.metric} className="rounded-full px-3 py-1 text-xs font-semibold" style={{ background: "rgba(255,255,255,.18)" }}>
              {t(`form.signal.${s.direction}`, { metric: t(`form.c.${s.metric === "weight" ? "steps" : s.metric}`, { defaultValue: s.metric }) })}
            </li>
          ))}
        </ul>
      )}
      <p className="tile-muted text-[11px]">{t("form.note")}</p>
    </section>
  );
}
