import { getViewAs } from "./api";
import { getPlatform } from "./platform";

// Optionaler lokaler Offline-Speicher (Opt-in). Standardmässig wird NICHTS gespeichert.
// Gespeichert werden nur ausdrücklich freigegebene, bereits geladene Dashboard-Zeitreihen
// (aggregierte Werte, keine Rohdaten, keine GPS-Daten). Abmeldung löscht alles.
const FLAG = "hd.offline.enabled";
const PREFIX = "hd.offline.v1:";
const scoped = (key: string) => PREFIX + (getPlatform() ? `${getPlatform()}:` : "") + key;

export const isOfflineEnabled = (): boolean => { try { return localStorage.getItem(FLAG) === "1"; } catch { return false; } };

export function setOfflineEnabled(on: boolean): void {
  try {
    if (on) localStorage.setItem(FLAG, "1"); else { localStorage.removeItem(FLAG); clearOfflineCache(); }
  } catch { /* nicht verfügbar */ }
}

export function clearOfflineCache(): void {
  try {
    for (const k of Object.keys(localStorage)) if (k.startsWith(PREFIX) || k === FLAG) localStorage.removeItem(k);
  } catch { /* nicht verfügbar */ }
}

export function saveOffline(key: string, value: unknown): void {
  if (!isOfflineEnabled() || getViewAs()) return; // Daten anderer Personen werden nie lokal gespeichert
  try { localStorage.setItem(scoped(key), JSON.stringify({ at: new Date().toISOString(), value })); } catch { /* Speicher voll */ }
}

export function loadOffline<T>(key: string): { at: string; value: T } | null {
  if (!isOfflineEnabled() || getViewAs()) return null;
  try { const s = localStorage.getItem(scoped(key)); return s ? JSON.parse(s) : null; } catch { return null; }
}
