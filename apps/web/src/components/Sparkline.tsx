import { createContext, useContext, useMemo, useState, type CSSProperties, type PointerEvent, type ReactNode } from "react";
import { nearestIndex } from "../lib/spark";

/** Gemeinsame Zeitachse: Fährt man über einen Verlauf, springen alle Verläufe der Gruppe auf denselben Tag. */
const ScrubCtx = createContext<{ frac: number | null; set: (f: number | null) => void } | null>(null);

export function ScrubGroup({ children, className }: { children: ReactNode; className?: string }) {
  const [frac, set] = useState<number | null>(null);
  return (
    <ScrubCtx.Provider value={{ frac, set }}>
      <div className={className} onPointerLeave={() => set(null)}>{children}</div>
    </ScrubCtx.Provider>
  );
}

/** Index des markierten Tags (gemeinsam in einer Gruppe, sonst je Verlauf) und Handler für den Verlauf. */
export function useScrub(values: (number | null)[]) {
  const ctx = useContext(ScrubCtx);
  const [local, setLocal] = useState<number | null>(null);
  const frac = ctx ? ctx.frac : local;
  const raw = frac === null ? -1 : nearestIndex(values, Math.round(frac * (values.length - 1)));
  const set = ctx ? ctx.set : setLocal;
  return { idx: raw >= 0 ? raw : null, set, leave: () => { if (!ctx) setLocal(null); } };
}

interface Props {
  values: (number | null)[];
  color: string;
  /** Üblicher Bereich (grau hinterlegt). */
  band?: [number, number] | null;
  bars?: boolean;
  height?: number;
  idx?: number | null;
  onFrac?: (f: number | null) => void;
  delay?: number;
  label: string;
  className?: string;
  style?: CSSProperties;
}

/** Kleiner Verlauf ohne Achsen. Linie/Fläche strecken sich auf die Breite; Marken sind HTML, damit sie rund bleiben. */
export function Sparkline({ values, color, band, bars = false, height = 56, idx = null, onFrac, delay = 0, label, className, style }: Props) {
  const n = values.length;
  const geo = useMemo(() => {
    const pts: [number, number][] = [];
    values.forEach((v, i) => { if (v !== null) pts.push([i, v]); });
    if (pts.length === 0) return null;
    let lo = Math.min(...pts.map((p) => p[1])), hi = Math.max(...pts.map((p) => p[1]));
    if (band) { lo = Math.min(lo, band[0]); hi = Math.max(hi, band[1]); }
    if (bars) lo = Math.min(0, lo);
    if (hi === lo) { hi += 1; lo -= 1; }
    if (!bars) { const p = (hi - lo) * 0.14; lo -= p; hi += p; }
    const X = (i: number) => (bars ? ((i + 0.5) / n) * 100 : n === 1 ? 50 : (i / (n - 1)) * 100);
    const Y = (v: number) => 5 + (1 - (v - lo) / (hi - lo)) * 90;
    return { pts, X, Y, lo };
  }, [values, band, bars, n]);

  if (!geo) return <div className={className} style={{ height, ...style }} role="img" aria-label={label} />;
  const { pts, X, Y, lo } = geo;
  const lastIdx = pts[pts.length - 1][0];
  const cur = idx ?? lastIdx;
  const sparse = !bars && pts.length < n * 0.55;
  const d = pts.map((p, j) => `${j ? "L" : "M"}${X(p[0]).toFixed(2)} ${Y(p[1]).toFixed(2)}`).join("");
  const bw = Math.max(0.35, (100 / n) * 0.66);

  const move = (e: PointerEvent<HTMLDivElement>) => {
    if (!onFrac) return;
    const r = e.currentTarget.getBoundingClientRect();
    onFrac(Math.min(1, Math.max(0, (e.clientX - r.left - 6) / Math.max(1, r.width - 12))));
  };

  return (
    <div className={`relative w-full touch-pan-y select-none ${className ?? ""}`} style={{ height, color, ...style }} role="img" aria-label={label}
      onPointerMove={move} onPointerDown={move}>
      <div className="spark-in absolute inset-x-1.5 inset-y-0" style={{ "--d": `${delay}s` } as CSSProperties}>
        <svg viewBox="0 0 100 100" preserveAspectRatio="none" className="absolute inset-0 size-full overflow-visible" aria-hidden>
          {band && <rect x="0" width="100" y={Y(band[1])} height={Math.max(1, Y(band[0]) - Y(band[1]))} fill="currentColor" opacity={0.16} />}
          {bars ? pts.map(([i, v]) => (
            <rect key={i} x={X(i) - bw / 2} width={bw} y={Y(v)} height={Math.max(0.8, Y(lo) - Y(v))} fill="currentColor" opacity={i === cur ? 1 : 0.5} />
          )) : pts.length > 1 && (
            <>
              {!sparse && <path d={`${d}L${X(lastIdx)} 100L${X(pts[0][0])} 100Z`} fill="currentColor" opacity={0.14} />}
              <path d={d} fill="none" stroke="currentColor" strokeWidth={sparse ? 1.2 : 2} strokeOpacity={sparse ? 0.6 : 1} strokeLinejoin="round" strokeLinecap="round" vectorEffect="non-scaling-stroke" />
            </>
          )}
          {idx !== null && !bars && <line x1={X(idx)} x2={X(idx)} y1="0" y2="100" stroke="currentColor" strokeOpacity={0.45} vectorEffect="non-scaling-stroke" />}
        </svg>
        {sparse && pts.map((p) => (
          <i key={p[0]} aria-hidden className="pointer-events-none absolute size-[5px] -translate-x-1/2 -translate-y-1/2 rounded-full bg-current opacity-60" style={{ left: `${X(p[0])}%`, top: `${Y(p[1])}%` }} />
        ))}
        {!bars && values[cur] !== null && (
          <i aria-hidden className="pointer-events-none absolute size-2.5 -translate-x-1/2 -translate-y-1/2 rounded-full bg-current"
            style={{ left: `${X(cur)}%`, top: `${Y(values[cur] as number)}%`, boxShadow: "0 0 0 2.5px var(--ring, var(--surface))" }} />
        )}
      </div>
    </div>
  );
}
