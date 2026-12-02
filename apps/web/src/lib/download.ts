import { platformHeader } from "./platform";
import { getToken, refreshAccess, withOwner } from "./api";

/** Lädt eine Exportdatei (CSV/JSON) mit Anmeldung herunter; berücksichtigt «Daten von …». */
export async function downloadExport(path: string, filename: string): Promise<void> {
  const token = getToken() ?? (await refreshAccess());
  const r = await fetch(`/api/v1${withOwner(path)}`, { headers: { ...platformHeader(), "X-Requested-With": "health-web", ...(token ? { Authorization: `Bearer ${token}` } : {}) } });
  if (!r.ok) throw new Error(String(r.status));
  const a = document.createElement("a");
  a.href = URL.createObjectURL(await r.blob()); a.download = filename; a.click(); URL.revokeObjectURL(a.href);
}
