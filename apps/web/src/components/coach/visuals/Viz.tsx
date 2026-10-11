import { useQuery } from "@tanstack/react-query";
import type { ReactNode } from "react";
import { useTranslation } from "react-i18next";
import { api } from "../../../lib/api";
import { formatNumber, isoDay } from "../../../lib/format";
import { useDailyForm, useTrainingLoad, type FormComponent } from "../../../lib/insights";
import type { SleepOverview } from "../../../lib/types";
import { levelKey } from "../../insights/FormScore";

/** Kennungen, die der Coach als [[viz:<id>]] setzen darf (dieselbe Liste steht im Coach-Prompt, `health_api/ai/coach.py`). */
export const VIZ_IDS = ["form", "recovery", "hrv", "sleep", "load"] as const;
export type VizId = (typeof VIZ_IDS)[number];

const hm = (h: number) => `${Math.floor(h)}:${String(Math.round((h % 1) * 60)).padStart(2, "0")}`;
const UNIT: Record<FormComponent["key"], string> = { resting_hr: "/min", hrv: "ms", sleep: "h", steps: "" };

function Frame({ id, title, caption, children }: { id: VizId; title: string; caption: string; children: ReactNode }) {
  return (
    <figure className="my-2 max-w-md rounded-2xl p-3" style={{ background: "var(--surface)", border: "1px solid var(--border)" }} data-viz={id}>
      <figcaption className="mb-2 text-sm font-bold">{title}</figcaption>
      {children}
      <p className="muted mt-2 text-xs leading-relaxed">{caption}</p>
    </figure>
  );
}

function NoData() {
  const { t } = useTranslation();
  return <p className="muted text-sm">{t("coach.viz.nodata")}</p>;
}

// ---- Tagesform: Tacho --------------------------------------------------------------------------------------------

const ZONES = [{ from: 0, to: 40, color: "#d9731a" }, { from: 40, to: 60, color: "#8b92a1" }, { from: 60, to: 75, color: "#12a06a" }, { from: 75, to: 100, color: "#0a7a50" }];
const polar = (a: number, r: number) => [120 + r * Math.cos((a * Math.PI) / 180), 120 - r * Math.sin((a * Math.PI) / 180)] as const;
const arc = (from: number, to: number, r: number) => {
  const [x1, y1] = polar(180 - 1.8 * from, r), [x2, y2] = polar(180 - 1.8 * to, r);
  return `M ${x1.toFixed(1)} ${y1.toFixed(1)} A ${r} ${r} 0 0 1 ${x2.toFixed(1)} ${y2.toFixed(1)}`;
};

function FormGauge() {
  const { t } = useTranslation();
  const q = useDailyForm();
  const score = q.data?.score ?? null;
  return (
    <Frame id="form" title={t("coach.viz.form.title")} caption={t("coach.viz.form.caption")}>
      {score === null ? <NoData /> : (
        <>
          <svg viewBox="0 0 240 150" role="img" aria-label={`${t("form.title")}: ${score} / 100, ${t(`form.level.${levelKey(score)}`)}`} className="w-full">
            {ZONES.map((z) => <path key={z.from} d={arc(z.from + 0.6, z.to - 0.6, 90)} stroke={z.color} strokeWidth="16" fill="none" />)}
            <g className="viz-needle" style={{ "--a": `${(score - 50) * 1.8}deg` } as React.CSSProperties}>
              <line x1="120" y1="120" x2="120" y2="42" stroke="var(--text)" strokeWidth="4" strokeLinecap="round" />
            </g>
            <circle cx="120" cy="120" r="9" fill="var(--text)" />
            <text x="22" y="142" fontSize="11" fill="var(--muted)" textAnchor="middle">0</text>
            <text x="120" y="22" fontSize="11" fill="var(--muted)" textAnchor="middle">50</text>
            <text x="218" y="142" fontSize="11" fill="var(--muted)" textAnchor="middle">100</text>
            <text x="120" y="146" fontSize="22" fontWeight="700" fill="var(--text)" textAnchor="middle">{score}</text>
          </svg>
          <p className="text-center text-sm font-semibold">{t(`form.level.${levelKey(score)}`)}</p>
        </>
      )}
    </Frame>
  );
}

// ---- Erholungsbilanz: Balken um die Mitte -------------------------------------------------------------------------

function RecoveryBalance() {
  const { t } = useTranslation();
  const q = useDailyForm();
  const rows = q.data?.components ?? [];
  const h = rows.length * 34 + 42;
  return (
    <Frame id="recovery" title={t("coach.viz.recovery.title")} caption={t("coach.viz.recovery.caption")}>
      {rows.length === 0 ? <NoData /> : (
        <svg viewBox={`0 0 320 ${h}`} role="img" className="w-full"
          aria-label={rows.map((c) => `${t(`form.c.${c.key}`)}: ${t(c.better ? "coach.viz.better" : c.worse ? "coach.viz.worse" : "coach.viz.usual")}`).join(", ")}>
          <line x1="205" y1="4" x2="205" y2={h - 28} stroke="var(--border-strong)" strokeWidth="1.5" />
          {rows.map((c, i) => {
            const len = Math.max(2, Math.abs(c.score - 50) / 50 * 100), good = c.score >= 50, y = 8 + i * 34;
            return (
              <g key={c.key}>
                <text x="0" y={y + 18} fontSize="13" fontWeight="600" fill="var(--text)">{t(`form.c.${c.key}`)}</text>
                <rect className="viz-grow" x={good ? 205 : 205 - len} y={y + 4} width={len} height="20" rx="6"
                  fill={c.better ? "var(--ok)" : c.worse ? "var(--warn)" : "var(--muted)"} opacity={c.better || c.worse ? 1 : 0.5}
                  style={{ transformOrigin: good ? "left center" : "right center" }} />
                <text x={good ? 205 + len + 5 : 205 - len - 5} y={y + 19} fontSize="12" fill="var(--text)" textAnchor={good ? "start" : "end"}>
                  {formatNumber(c.value, c.key === "steps" ? 0 : 1)} {UNIT[c.key]}
                </text>
              </g>
            );
          })}
          <text x="110" y={h - 8} fontSize="11" fill="var(--muted)" textAnchor="middle">{t("coach.viz.worse")}</text>
          <text x="205" y={h - 8} fontSize="11" fill="var(--muted)" textAnchor="middle">{t("coach.viz.usual")}</text>
          <text x="300" y={h - 8} fontSize="11" fill="var(--muted)" textAnchor="middle">{t("coach.viz.better")}</text>
        </svg>
      )}
    </Frame>
  );
}

// ---- HRV: Abstände zwischen Herzschlägen --------------------------------------------------------------------------

function beats(intervals: number[], x0 = 24, y = 36) {
  let x = x0;
  const xs = [x];
  for (const ms of intervals) { x += ms / 10; xs.push(x); }
  const path = xs.map((px) => `M ${px - 8} ${y} L ${px - 3} ${y} L ${px - 1} ${y + 7} L ${px + 1} ${y - 24} L ${px + 4} ${y + 10} L ${px + 7} ${y} L ${px + 12} ${y}`).join(" ");
  return { xs, path, y };
}

function HrvStrip({ intervals, y0, label }: { intervals: number[]; y0: number; label: string }) {
  const b = beats(intervals, 24, y0 + 40);
  return (
    <g>
      <text x="0" y={y0 + 10} fontSize="11" fontWeight="600" fill="var(--text)">{label}</text>
      <path d={b.path} stroke="var(--text)" strokeWidth="2.2" fill="none" strokeLinecap="round" strokeLinejoin="round" />
      {intervals.map((ms, i) => (
        <g key={i}>
          <line x1={b.xs[i] + 1} y1={y0 + 62} x2={b.xs[i + 1] + 1} y2={y0 + 62} stroke="#5b6cff" strokeWidth="3" strokeLinecap="round" />
          <text x={(b.xs[i] + b.xs[i + 1]) / 2 + 1} y={y0 + 77} fontSize="11" fill="var(--muted)" textAnchor="middle">{ms} ms</text>
        </g>
      ))}
    </g>
  );
}

function HrvExplainer() {
  const { t } = useTranslation();
  const q = useDailyForm();
  const hrv = q.data?.components.find((c) => c.key === "hrv");
  return (
    <Frame id="hrv" title={t("coach.viz.hrv.title")} caption={t("coach.viz.hrv.caption")}>
      <svg viewBox="0 0 320 196" role="img" aria-label={t("coach.viz.hrv.aria")} className="w-full">
        <HrvStrip intervals={[820, 1010, 880]} y0={0} label={t("coach.viz.hrv.relaxed")} />
        <HrvStrip intervals={[780, 780, 780]} y0={100} label={t("coach.viz.hrv.strained")} />
      </svg>
      {hrv && <p className="mt-1 text-sm font-semibold">{t("coach.viz.hrv.mine", { value: formatNumber(hrv.value, 0), baseline: formatNumber(hrv.baseline, 0) })}</p>}
    </Frame>
  );
}

// ---- Schlafphasen: Schema einer Nacht ------------------------------------------------------------------------------

const STAGES = { wake: { y: 18, color: "#e8a33d" }, rem: { y: 50, color: "#6f8cf7" }, core: { y: 82, color: "#5aa7c9" }, deep: { y: 114, color: "#3b4fb8" } } as const;
type Stage = keyof typeof STAGES;
const NIGHT: [Stage, number][] = [
  ["core", 20], ["deep", 40], ["core", 20], ["rem", 14], ["core", 30], ["deep", 30], ["core", 25], ["rem", 22], ["core", 40],
  ["rem", 30], ["wake", 4], ["core", 30], ["rem", 40], ["wake", 5],
];

function SleepStages() {
  const { t } = useTranslation();
  const to = new Date(), from = new Date();
  from.setDate(from.getDate() - 14);
  const q = useQuery({ queryKey: ["sleep", "coach-viz", isoDay(from)], queryFn: () => api<SleepOverview>(`/sleep/nights?from=${isoDay(from)}&to=${isoDay(to)}`), retry: false, staleTime: 5 * 60_000 });
  const nights = (q.data?.nights ?? []).filter((n) => n.asleep_s > 0);
  const avg = (k: "asleep_s" | "deep_s" | "rem_s") => nights.reduce((s, n) => s + n[k], 0) / nights.length / 3600;
  const total = NIGHT.reduce((s, [, m]) => s + m, 0), W = 252;
  let x = 60, prev: Stage | null = null;
  const parts = NIGHT.map(([stage, min], i) => {
    const w = (min / total) * W, el = (
      <g key={i}>
        {prev && <line x1={x} x2={x} y1={STAGES[prev].y + 7} y2={STAGES[stage].y + 7} stroke="var(--border-strong)" strokeWidth="1.5" />}
        <rect x={x} y={STAGES[stage].y} width={Math.max(w, 2)} height="14" rx="3" fill={STAGES[stage].color} />
      </g>
    );
    x += w; prev = stage;
    return el;
  });
  return (
    <Frame id="sleep" title={t("coach.viz.sleep.title")} caption={t("coach.viz.sleep.caption")}>
      <svg viewBox="0 0 320 156" role="img" aria-label={t("coach.viz.sleep.aria")} className="w-full">
        {(Object.keys(STAGES) as Stage[]).map((s) => (
          <g key={s}>
            <line x1="56" x2="316" y1={STAGES[s].y + 7} y2={STAGES[s].y + 7} stroke="var(--border)" strokeDasharray="2 4" />
            <text x="0" y={STAGES[s].y + 11} fontSize="12" fontWeight="600" fill="var(--text)">{t(`coach.viz.sleep.stage.${s}`)}</text>
          </g>
        ))}
        {parts}
        <text x="60" y="148" fontSize="11" fill="var(--muted)">{t("coach.viz.sleep.start")}</text>
        <text x="312" y="148" fontSize="11" fill="var(--muted)" textAnchor="end">{t("coach.viz.sleep.end")}</text>
      </svg>
      {nights.length > 0 && (
        <p className="mt-1 text-sm font-semibold">
          {t("coach.viz.sleep.mine", { asleep: hm(avg("asleep_s")), deep: hm(avg("deep_s")), rem: hm(avg("rem_s")) })}
        </p>
      )}
    </Frame>
  );
}

// ---- Trainingsbelastung: Zonen -------------------------------------------------------------------------------------

const LOAD_ZONES = [
  { from: 0, to: 0.8, color: "#4c9aff", st: "low" }, { from: 0.8, to: 1.3, color: "#3fcf8e", st: "optimal" },
  { from: 1.3, to: 1.5, color: "#f5a524", st: "high" }, { from: 1.5, to: 2, color: "#ff6b7a", st: "very_high" },
] as const;

function LoadZones() {
  const { t } = useTranslation();
  const q = useTrainingLoad();
  const d = q.data;
  const ratio = d?.ratio ?? null;
  const px = (r: number) => 12 + (Math.min(2, Math.max(0, r)) / 2) * 296;
  return (
    <Frame id="load" title={t("coach.viz.load.title")} caption={t("coach.viz.load.caption")}>
      {!d || ratio === null ? <p className="muted text-sm">{t("load.status.unknown")}</p> : (
        <>
          <svg viewBox="0 0 320 96" role="img" aria-label={`${t("load.ratio")}: ${formatNumber(ratio, 2)}, ${t(`load.status.${d.status}`)}`} className="w-full">
            {LOAD_ZONES.map((z) => <rect key={z.st} x={px(z.from)} y="40" width={px(z.to) - px(z.from)} height="18" fill={z.color} />)}
            <polygon points={`${px(ratio) - 8},22 ${px(ratio) + 8},22 ${px(ratio)},38`} fill="var(--text)" />
            <text x={px(ratio)} y="16" fontSize="13" fontWeight="700" fill="var(--text)" textAnchor="middle">{formatNumber(ratio, 2)}</text>
            {[0, 0.8, 1.3, 1.5, 2].map((v) => <text key={v} x={px(v)} y="74" fontSize="11" fill="var(--muted)" textAnchor="middle">{formatNumber(v, 1)}</text>)}
            {LOAD_ZONES.map((z) => <text key={z.st} x={(px(z.from) + px(z.to)) / 2} y="90" fontSize="10" fill="var(--muted)" textAnchor="middle">{t(`load.status.${z.st}`)}</text>)}
          </svg>
          <p className="mt-1 text-sm font-semibold">{t("coach.viz.load.mine", { acute: formatNumber(d.acute_load, 0), chronic: formatNumber(d.chronic_load, 0) })}</p>
        </>
      )}
    </Frame>
  );
}

const MAP: Record<VizId, () => ReactNode> = {
  form: () => <FormGauge />, recovery: () => <RecoveryBalance />, hrv: () => <HrvExplainer />, sleep: () => <SleepStages />, load: () => <LoadZones />,
};

/** Zeigt eine der bekannten Erklärgrafiken; alles andere wird nie gerendert (der Marker kommt vom Modell, also als Daten behandeln). */
export function Viz({ id }: { id: string }) {
  return (VIZ_IDS as readonly string[]).includes(id) ? <>{MAP[id as VizId]()}</> : null;
}
