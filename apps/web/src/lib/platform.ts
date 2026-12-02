import type { Origin } from "./origin";

/** Schalter «Beide / iOS / Android». `null` = beide. Der Server filtert nach dem Kopf `X-Data-Platform`. */
const KEY = "hd.platform";
const valid = (v: string | null): Origin | null => (v === "apple_health" || v === "health_connect" ? v : null);

let current: Origin | null = (() => { try { return valid(localStorage.getItem(KEY)); } catch { return null; } })();
const listeners = new Set<() => void>();

export const getPlatform = () => current;
export function setPlatform(v: Origin | null): void {
  current = v;
  try { v ? localStorage.setItem(KEY, v) : localStorage.removeItem(KEY); } catch { /* privater Modus */ }
  listeners.forEach((l) => l());
}
export const subscribePlatform = (l: () => void) => { listeners.add(l); return () => { listeners.delete(l); }; };
export const platformHeader = (): Record<string, string> => (current ? { "X-Data-Platform": current } : {});
