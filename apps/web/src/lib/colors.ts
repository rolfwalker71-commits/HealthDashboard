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
