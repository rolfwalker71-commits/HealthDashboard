import { useTranslation } from "react-i18next";
import type { Ring } from "../lib/types";

/** Drei konzentrische Ringe (Bewegen, Training, Stehen). Ein Wert über dem Ziel füllt den Ring vollständig. */
export function Rings({ ring, size = 120 }: { ring: Ring; size?: number }) {
  const { t } = useTranslation();
  const items = [
    { v: ring.active_energy_kcal, g: ring.active_energy_goal, color: "#ef4444", label: t("rings.move"), unit: "kcal" },
    { v: ring.exercise_min, g: ring.exercise_goal, color: "#22c55e", label: t("rings.exercise"), unit: "min" },
    { v: ring.stand_hours, g: ring.stand_goal, color: "#06b6d4", label: t("rings.stand"), unit: "h" },
  ];
  const c = size / 2, stroke = size / 11;
  const text = items.map((i) => `${i.label}: ${i.v ?? "–"}${i.g ? ` / ${i.g}` : ""} ${i.unit}`).join(", ");
  return (
    <svg role="img" aria-label={text} width={size} height={size} viewBox={`0 0 ${size} ${size}`}>
      {items.map((it, i) => {
        const r = c - stroke / 2 - i * (stroke + 2), circ = 2 * Math.PI * r;
        const frac = it.g && it.v != null ? Math.min(it.v / it.g, 1) : 0;
        return (
          <g key={it.label} transform={`rotate(-90 ${c} ${c})`}>
            <circle cx={c} cy={c} r={r} fill="none" stroke={it.color} strokeOpacity={0.2} strokeWidth={stroke} />
            <circle cx={c} cy={c} r={r} fill="none" stroke={it.color} strokeWidth={stroke} strokeLinecap="round"
              strokeDasharray={`${circ * frac} ${circ}`} />
          </g>
        );
      })}
    </svg>
  );
}
