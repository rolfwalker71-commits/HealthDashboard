import { platformHeader } from "./platform";
// Zugriff auf die REST-API. Das Access-Token lebt nur im Arbeitsspeicher; das Refresh-Token liegt als
// HttpOnly-Cookie (für JavaScript unsichtbar). Es gibt keinerlei Token im localStorage.
const XHR = { "X-Requested-With": "health-web" };
let accessToken: string | null = null;
let refreshing: Promise<string | null> | null = null;
let onSessionLost: (() => void) | null = null;

export class ApiError extends Error {
  constructor(public status: number, message: string) { super(message); }
}

export const setSessionLostHandler = (fn: (() => void) | null) => { onSessionLost = fn; };
export const hasToken = () => accessToken !== null;
export const getToken = () => accessToken;
export const clearToken = () => { accessToken = null; };

// «Daten von …»: Anzeige freigegebener Daten eines Familienmitglieds. Nur lesend; der Server prüft jede Anfrage.
let viewAs: string | null = null;
const OWNER_PATHS = [/^\/data\/(types|series|latest|samples)/, /^\/workouts/, /^\/sleep\//, /^\/activity\/rings/, /^\/analysis\/(series|stats|correlation|export)/, /^\/insights\//];
export const getViewAs = () => viewAs;
const viewListeners = new Set<() => void>();
export const setViewAs = (id: string | null) => { viewAs = id; viewListeners.forEach((l) => l()); };
export const subscribeViewAs = (l: () => void) => { viewListeners.add(l); return () => { viewListeners.delete(l); }; };
export function withOwner(path: string): string {
  if (!viewAs || path.includes("owner=") || !OWNER_PATHS.some((r) => r.test(path))) return path;
  return `${path}${path.includes("?") ? "&" : "?"}owner=${viewAs}`;
}

export function refreshAccess(): Promise<string | null> {
  if (!refreshing) {
    refreshing = (async () => {
      try {
        const r = await fetch("/api/v1/auth/web/refresh", { method: "POST", headers: XHR, credentials: "same-origin" });
        if (!r.ok) { accessToken = null; return null; }
        accessToken = (await r.json()).access_token as string;
        return accessToken;
      } catch { return null; }
    })().finally(() => { refreshing = null; });
  }
  return refreshing;
}

async function detail(r: Response): Promise<string> {
  try {
    const j = await r.json();
    if (typeof j.detail === "string") return j.detail;
    if (Array.isArray(j.detail)) return j.detail.map((d: { msg?: string }) => d.msg).join("; ");
  } catch { /* kein JSON */ }
  return r.statusText || `HTTP ${r.status}`;
}

export async function api<T = unknown>(path: string, init: { method?: string; body?: unknown; auth?: boolean; as?: "json" | "blob" } = {}): Promise<T> {
  const url = (init.method ?? (init.body !== undefined ? "POST" : "GET")) === "GET" ? withOwner(path) : path;
  const doFetch = () => fetch(`/api/v1${url}`, {
    method: init.method ?? (init.body !== undefined ? "POST" : "GET"),
    credentials: "same-origin",
    headers: {
      ...XHR,
      ...platformHeader(),
      ...(init.body !== undefined ? { "Content-Type": "application/json" } : {}),
      ...(init.auth !== false && accessToken ? { Authorization: `Bearer ${accessToken}` } : {}),
    },
    body: init.body !== undefined ? JSON.stringify(init.body) : undefined,
  });
  let r = await doFetch();
  if (r.status === 401 && init.auth !== false) {
    if (await refreshAccess()) r = await doFetch();
    else { onSessionLost?.(); throw new ApiError(401, await detail(r)); }
  }
  if (!r.ok) throw new ApiError(r.status, await detail(r));
  if (r.status === 204) return undefined as T;
  return init.as === "blob" ? ((await r.blob()) as T) : ((await r.json()) as T);
}

export async function webLogin(email: string, password: string): Promise<void> {
  const r = await api<{ access_token: string }>("/auth/web/login", { body: { email, password }, auth: false });
  accessToken = r.access_token;
}

export async function webLogout(): Promise<void> {
  try { await api("/auth/web/logout", { method: "POST", auth: false }); } finally { accessToken = null; }
}
