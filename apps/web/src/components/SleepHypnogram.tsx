import { useTranslation } from "react-i18next";
import { formatDuration, formatTime } from "../lib/format";

export interface Segment { start: string; end: string; stage: number }

/** Farben der Schlafphasen (HealthKit-Werte: 0 im Bett, 1 ohne Phasen, 2 wach, 3 Kern, 4 tief, 5 REM). */
export const STAGE_COLOR: Record<number, string> = { 0: "#cbd5e1", 1: "#94a3b8", 2: "#f59e0b", 3: "#6366f1", 4: "#4338ca", 5: "#a855f7" };
const ORDER = [2, 5, 3, 1, 4, 0]; // oben wach, unten tief
const ROW = 34, W = 1000;

/** Gültige Segmente mit Zeitstempeln in Millisekunden; ungültige oder leere Einträge fallen weg. */
export function cleanSegments(segs: Segment[] | undefined) {
  return (segs ?? [])
    .map((s) => ({ a: Date.parse(s.start), b: Date.parse(s.end), stage: Number(s.stage) }))
    .filter((s) => Number.isFinite(s.a) && Number.isFinite(s.b) && s.b > s.a && s.stage in STAGE_COLOR)
    .sort((x, y) => x.a - y.a);
}

export const BRIDGE_MS = 10 * 60_000;

/** Verbindungen zwischen aufeinanderfolgenden Phasen (wie in Health-Apps): senkrechte Linie am Beginn der nächsten Phase,
 *  auch über kleine Lücken (bis `maxGap`), nur bei Wechsel der Phase. */
export function connectors(segs: { a: number; b: number; stage: number }[], maxGap = BRIDGE_MS) {
  const out: { at: number; from: number; to: number }[] = [];
  for (let i = 1; i < segs.length; i++) {
    const p = segs[i - 1], s = segs[i];
    if (p.stage !== s.stage && s.a - p.b <= maxGap) out.push({ at: s.a, from: p.stage, to: s.stage });
  }
  return out;
}

/** Volle Stunden im Bereich (Schrittweite wächst mit der Dauer, damit die Beschriftung nicht überläuft). */
export function hourTicks(t0: number, t1: number): number[] {
  const hours = (t1 - t0) / 3_600_000;
  const step = hours <= 5 ? 1 : hours <= 12 ? 2 : 4;
  const out: number[] = [];
  for (let t = Math.ceil(t0 / 3_600_000) * 3_600_000; t <= t1; t += step * 3_600_000) out.push(t);
  return out;
}

/** Schlafphasen einer Nacht als Zeitleiste in reinem SVG (kein Diagramm-Baukasten): je Phase eine Zeile, ein Balken je Segment. */
export function SleepHypnogram({ segments, timeZone, names, label }: { segments: Segment[] | undefined; timeZone?: string; names: Record<number, string>; label: string }) {
  const { t } = useTranslation();
  const segs = cleanSegments(segments);
  if (segs.length === 0) return <p className="muted text-sm">{t("sleep.noStages")}</p>;
  const lanes = ORDER.filter((s) => segs.some((x) => x.stage === s));
  const t0 = segs[0].a, t1 = Math.max(...segs.map((s) => s.b)), span = t1 - t0;
  const x = (ms: number) => ((ms - t0) / span) * W;
  const lane = (stage: number) => lanes.indexOf(stage);
  const height = lanes.length * ROW;
  const ticks = hourTicks(t0, t1);
  return (
    <div role="img" aria-label={label} className="select-none">
      <div className="flex">
        <ul className="w-20 shrink-0 text-[11px] sm:w-28 sm:text-xs" style={{ height }} aria-hidden>
          {lanes.map((s) => <li key={s} className="flex items-center justify-end pr-2" style={{ height: ROW }}>{names[s]}</li>)}
        </ul>
        <svg viewBox={`0 0 ${W} ${height}`} preserveAspectRatio="none" className="min-w-0 flex-1" style={{ height }} aria-hidden>
          {lanes.map((s, i) => <line key={s} x1="0" x2={W} y1={i * ROW + ROW / 2} y2={i * ROW + ROW / 2} stroke="var(--border)" strokeDasharray="3 6" vectorEffect="non-scaling-stroke" />)}
          {ticks.map((tk) => <line key={tk} x1={x(tk)} x2={x(tk)} y1="0" y2={height} stroke="var(--border)" vectorEffect="non-scaling-stroke" />)}
          {connectors(segs).map((c, i) => (
            <line key={`c${i}`} data-connector="" x1={x(c.at)} x2={x(c.at)} y1={lane(c.from) * ROW + ROW / 2} y2={lane(c.to) * ROW + ROW / 2}
              stroke={STAGE_COLOR[c.to]} strokeWidth="2" strokeOpacity="0.85" vectorEffect="non-scaling-stroke" />
          ))}
          {segs.map((s, i) => (
            <rect key={i} data-stage={s.stage} x={x(s.a)} y={lane(s.stage) * ROW + 7} width={Math.max(2, x(s.b) - x(s.a))} height={ROW - 14} rx="2" fill={STAGE_COLOR[s.stage]}>
              <title>{`${names[s.stage]} ${formatTime(new Date(s.a), timeZone)}–${formatTime(new Date(s.b), timeZone)} (${formatDuration((s.b - s.a) / 1000)})`}</title>
            </rect>
          ))}
        </svg>
      </div>
      <div className="relative ml-20 mt-1 h-5 text-[11px] sm:ml-28" style={{ color: "var(--muted)" }} aria-hidden>
        {ticks.map((tk) => (
          <span key={tk} className="absolute -translate-x-1/2 tabular-nums" style={{ left: `${(x(tk) / W) * 100}%` }}>{formatTime(new Date(tk), timeZone)}</span>
        ))}
      </div>
    </div>
  );
}
