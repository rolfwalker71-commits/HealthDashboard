import { ArrowDown, ArrowUp, Minus } from "lucide-react";
import { useTranslation } from "react-i18next";
import { useDailyForm, type FormComponent } from "../../lib/insights";
import { formatNumber } from "../../lib/format";
import { toneColor } from "../../lib/colors";
import { Card } from "../ui";

const COMP_TONE: Record<FormComponent["key"], string> = { resting_hr: "heart", hrv: "mindfulness", sleep: "sleep", steps: "activity" };

/** Ring 0–100: 50 = wie üblich. Farbe wandert von Korall (tief) über Bernstein zu Grün (gut). */
export function scoreColor(score: number): string {
  const dark = document.documentElement.classList.contains("dark");
  return score < 35 ? (dark ? "#ff6b7a" : "#e5484d") : score < 45 ? (dark ? "#ff9f5a" : "#d9731a") : score <= 60 ? (dark ? "#f5c04d" : "#c99400") : (dark ? "#3fcf8e" : "#12a06a");
}
export const levelKey = (s: number) => (s < 40 ? "low" : s <= 60 ? "mid" : s <= 75 ? "good" : "high");

export function ScoreRing({ score, size = 132 }: { score: number; size?: number }) {
  const r = (size - 14) / 2, c = 2 * Math.PI * r, col = scoreColor(score);
  return (
    <svg width={size} height={size} viewBox={`0 0 ${size} ${size}`} role="img" aria-label={`${score} / 100`}>
      <circle cx={size / 2} cy={size / 2} r={r} fill="none" stroke="var(--border)" strokeWidth={10} />
      <circle cx={size / 2} cy={size / 2} r={r} fill="none" stroke={col} strokeWidth={10} strokeLinecap="round"
        strokeDasharray={`${(c * score) / 100} ${c}`} transform={`rotate(-90 ${size / 2} ${size / 2})`} style={{ transition: "stroke-dasharray .8s ease" }} />
      <text x="50%" y="50%" textAnchor="middle" dominantBaseline="central" className="stat-value" style={{ fontSize: size * 0.36, fill: col }}>{score}</text>
    </svg>
  );
}

function Delta({ pct }: { pct: number | null }) {
  const { t } = useTranslation();
  if (pct === null) return null;
  const Icon = Math.abs(pct) < 0.5 ? Minus : pct > 0 ? ArrowUp : ArrowDown;
  return <span className="muted inline-flex items-center gap-0.5 text-xs"><Icon className="size-3" aria-hidden />{t("form.vsAvg", { pct: `${pct > 0 ? "+" : ""}${formatNumber(pct, 0)} %` })}</span>;
}

export function FormScore() {
  const { t } = useTranslation();
  const q = useDailyForm();
  if (q.isError) return null; // Server ohne diese Funktion oder keine Freigabe: still ausblenden
  if (q.isPending) return <Card className="h-44 animate-pulse" aria-hidden />;
  const d = q.data;
  const diff = d.score !== null && d.previous_score !== null ? d.score - d.previous_score : null;
  return (
    <Card className="panel-tone" style={{ "--tone": d.score !== null ? scoreColor(d.score) : toneColor("accent") } as React.CSSProperties}>
      <div className="flex items-center justify-between gap-2"><h2 className="panel-title">{t("form.title")}</h2><span className="muted text-xs">{t("form.hint")}</span></div>
      {d.score === null ? <p className="muted mt-3 text-sm">{t("form.noData")}</p> : (
        <div className="mt-3 flex flex-wrap items-center gap-x-8 gap-y-4">
          <div className="flex items-center gap-4">
            <ScoreRing score={d.score} />
            <div>
              <div className="text-lg font-semibold" style={{ color: scoreColor(d.score) }}>{t(`form.level.${levelKey(d.score)}`)}</div>
              <div className="muted text-xs">{diff === null ? "" : diff === 0 ? t("form.same") : t("form.vsYesterday", { delta: `${diff > 0 ? "+" : ""}${diff}` })}</div>
            </div>
          </div>
          <ul className="grid min-w-60 flex-1 gap-2 sm:grid-cols-2">
            {d.components.map((c) => (
              <li key={c.key} className="rounded-md border p-2.5" style={{ borderColor: "var(--border)", borderLeft: `3px solid ${toneColor(COMP_TONE[c.key])}` }}>
                <div className="muted text-xs">{t(`form.c.${c.key}`)}</div>
                <div className="flex items-baseline gap-2"><span className="stat-value text-3xl" style={{ color: toneColor(COMP_TONE[c.key]) }}>{formatNumber(c.value, c.key === "steps" ? 0 : 1)}</span><Delta pct={c.delta_pct} /></div>
              </li>
            ))}
          </ul>
        </div>
      )}
      {d.signals.length > 0 && (
        <div className="mt-3 border-t pt-3" style={{ borderColor: "var(--border)" }}>
          <div className="muted mb-1 text-xs font-medium">{t("form.signals")}</div>
          <ul className="flex flex-wrap gap-2">{d.signals.map((s) => (
            <li key={s.metric} className="rounded-full border px-2.5 py-0.5 text-xs" style={{ borderColor: "var(--border-strong)" }}>{t(`form.signal.${s.direction}`, { metric: t(`form.c.${s.metric === "weight" ? "steps" : s.metric}`, { defaultValue: s.metric }) })}</li>
          ))}</ul>
        </div>
      )}
      <p className="muted mt-3 text-[11px]">{t("form.note")}</p>
    </Card>
  );
}
