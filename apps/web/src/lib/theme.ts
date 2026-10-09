export type Theme = "light" | "dark" | "system";

export function getTheme(): Theme {
  try { const t = localStorage.getItem("hd.theme"); return t === "light" || t === "dark" ? t : "system"; } catch { return "system"; }
}

export function applyTheme(t: Theme): void {
  try { t === "system" ? localStorage.removeItem("hd.theme") : localStorage.setItem("hd.theme", t); } catch { /* privater Modus */ }
  const dark = t === "dark" || (t === "system" && matchMedia("(prefers-color-scheme: dark)").matches);
  document.documentElement.classList.toggle("dark", dark);
}

export function watchSystemTheme(): () => void {
  const mq = matchMedia("(prefers-color-scheme: dark)");
  const fn = () => { if (getTheme() === "system") applyTheme("system"); };
  mq.addEventListener("change", fn);
  return () => mq.removeEventListener("change", fn);
}
