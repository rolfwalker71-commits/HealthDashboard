/** Farbkonzept: jeder Gesundheitsbereich hat eine eigene Farbe (hell, dunkel). Panels, Kennzahlen, Diagramme und Navigation übernehmen sie. */
const TONES: Record<string, [light: string, dark: string]> = {
  heart: ["#e5484d", "#ff6b7a"],        // Herz: Korall-Rot
  activity: ["#12a06a", "#3fcf8e"],     // Aktivität: Grün
  workout: ["#12a06a", "#3fcf8e"],
  sleep: ["#5b4bd6", "#9a8cff"],        // Schlaf: Indigo
  body: ["#d98a00", "#f5a524"],         // Körper: Bernstein
  mobility: ["#2a78d6", "#4c9aff"],     // Mobilität: Blau
  respiratory: ["#0e9bb5", "#38cfe6"],  // Atmung: Türkis
  nutrition: ["#6f9c14", "#a6d63b"],    // Ernährung: Limette
  audio: ["#c2410c", "#ff8a4c"],        // Gehör: Orange
  mindfulness: ["#8b5cf6", "#b79bff"],  // Achtsamkeit: Violett
  hrv: ["#7a4bdc", "#b79bff"],          // Herzfrequenzvariabilität: Violett
  reproductive: ["#d6336c", "#ff7ab0"], // Zyklus: Rosa
  symptoms: ["#c9742b", "#ffa05e"],     // Symptome: Kupfer
  analysis: ["#8b5cf6", "#b79bff"],
  goals: ["#d6336c", "#ff7ab0"],
  family: ["#d6336c", "#ff7ab0"],
  reports: ["#0e9bb5", "#38cfe6"],
  assistant: ["#8b5cf6", "#b79bff"],
  settings: ["#64748b", "#94a3b8"],
  accent: ["#2a68c8", "#6e9fff"],
};

/** Farbfelder: kräftige Flächen mit weisser Schrift (Kontrast >= 4.5:1), in hell und dunkel gleich. */
const SOLID: Record<string, string> = {
  heart: "#c92a35", activity: "#0a7a50", workout: "#0a7a50", sleep: "#4a3bc0", body: "#96590a", mobility: "#1f66c2",
  respiratory: "#0a7f95", nutrition: "#587a0a", audio: "#b2410c", mindfulness: "#6a3fd1", hrv: "#6a3fd1",
  reproductive: "#b82a5c", symptoms: "#a05a1c", other: "#4a5568", form: "#b4440e", ink: "#1b1e26",
};
export const solidColor = (tone: string | undefined): string => SOLID[tone ?? "ink"] ?? SOLID.other;

/** Textfarbe eines Bereichs als CSS-Variable (folgt hell/dunkel ohne neues Rendern; Kontrast >= 4.5:1). */
export const inkColor = (tone: string | undefined): string => `var(--ink-${tone && TONES[tone] ? tone : "accent"})`;

const dark = () => typeof document !== "undefined" && document.documentElement.classList.contains("dark");

export function toneColor(tone: string | undefined): string {
  const [l, d] = TONES[tone ?? "accent"] ?? TONES.accent;
  return dark() ? d : l;
}

/** Bereichsfarbe passend zum Pfad (für Seitenhintergrund und Kennzahlen). */
export function toneForPath(pathname: string): string {
  if (pathname.startsWith("/gesundheit/schlaf")) return "sleep";
  if (pathname.startsWith("/aktivitaeten")) return "activity";
  if (pathname.startsWith("/gesundheit")) return "heart";
  if (pathname.startsWith("/analysen")) return "analysis";
  if (pathname.startsWith("/assistent")) return "assistant";
  if (pathname.startsWith("/berichte")) return "reports";
  if (pathname.startsWith("/ziele")) return "goals";
  if (pathname.startsWith("/familie")) return "family";
  if (pathname.startsWith("/einstellungen")) return "settings";
  return "accent";
}
