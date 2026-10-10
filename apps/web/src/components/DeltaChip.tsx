import { ArrowDown, ArrowUp, Minus } from "lucide-react";
import { useTranslation } from "react-i18next";
import { formatNumber } from "../lib/format";
import { deltaTone, goodDirection } from "../lib/spark";

/** Abweichung gegenüber dem Schnitt der letzten 28 Tage. Farbe nur, wo «besser/schlechter» anerkannt ist; immer mit Pfeil und Vorzeichen. */
export function DeltaChip({ pct, type, onColor = false, className = "", label }: { pct: number | null; type?: string; onColor?: boolean; className?: string; label?: string }) {
  const { t } = useTranslation();
  if (pct === null) return null;
  const flat = Math.abs(pct) < 0.5;
  const Icon = flat ? Minus : pct > 0 ? ArrowUp : ArrowDown;
  const tone = deltaTone(pct, type ? goodDirection(type) : 0);
  const color = onColor ? "" : tone === "good" ? "text-[var(--ok)]" : tone === "bad" ? "text-[var(--bad)]" : "muted";
  const sign = flat ? "" : pct > 0 ? "+" : "−";
  return (
    <span className={`chip ${onColor ? "chip-on" : color} ${className}`} title={label ?? t("spark.vsBaseline")}>
      <Icon className="size-3" aria-hidden />{sign}{formatNumber(Math.abs(pct), 0)} %
      <span className="sr-only"> {label ?? t("spark.vsBaseline")}</span>
    </span>
  );
}
