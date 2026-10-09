import { Activity, Bike, Dumbbell, Footprints, Mountain, Snowflake, Waves, Flower2, type LucideIcon } from "lucide-react";

const ICONS: Record<string, LucideIcon> = {
  running: Footprints, walking: Footprints, hiking: Mountain, cycling: Bike, swimming: Waves,
  traditionalStrengthTraining: Dumbbell, functionalStrengthTraining: Dumbbell, highIntensityIntervalTraining: Activity,
  yoga: Flower2, downhillSkiing: Snowflake, crossCountrySkiing: Snowflake, snowboarding: Snowflake,
};
export const sportIcon = (name: string): LucideIcon => ICONS[name] ?? Activity;

/** Tempo in min/km als "5:12/km" */
export function formatPace(secPerKm: number | null | undefined): string {
  if (!secPerKm || !Number.isFinite(secPerKm)) return "–";
  const total = Math.round(secPerKm);
  return `${Math.floor(total / 60)}:${String(total % 60).padStart(2, "0")}/km`;
}
export const kmh = (ms: number | null | undefined) => (ms == null ? null : ms * 3.6);
