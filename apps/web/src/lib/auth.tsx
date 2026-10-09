import { useQueryClient } from "@tanstack/react-query";
import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { api, refreshAccess, setSessionLostHandler, webLogin, webLogout } from "./api";
import { clearOfflineCache } from "./offline";
import type { User } from "./types";
import { setLanguage } from "../i18n";

interface AuthState {
  user: User | null;
  ready: boolean;
  login: (email: string, password: string) => Promise<void>;
  logout: () => Promise<void>;
  reload: () => Promise<void>;
}
const Ctx = createContext<AuthState | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const qc = useQueryClient();
  const [user, setUser] = useState<User | null>(null);
  const [ready, setReady] = useState(false);

  const load = useCallback(async () => {
    const me = await api<User>("/me");
    setUser(me);
    if (!localStorage.getItem("hd.lang")) setLanguage(me.locale === "en" ? "en" : "de");
  }, []);

  const wipe = useCallback(() => {
    // Benutzerbezogene lokale Daten bei Abmeldung/Sitzungsende vollständig entfernen.
    qc.clear();
    clearOfflineCache();
    setUser(null);
  }, [qc]);

  useEffect(() => {
    setSessionLostHandler(wipe);
    let alive = true;
    (async () => {
      if (await refreshAccess()) { try { await load(); } catch { /* Sitzung ungültig */ } }
      if (alive) setReady(true);
    })();
    return () => { alive = false; setSessionLostHandler(null); };
  }, [load, wipe]);

  const value = useMemo<AuthState>(() => ({
    user, ready,
    login: async (email, password) => { await webLogin(email, password); await load(); },
    logout: async () => { try { await webLogout(); } finally { wipe(); } },
    reload: load,
  }), [user, ready, load, wipe]);

  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export function useAuth(): AuthState {
  const v = useContext(Ctx);
  if (!v) throw new Error("AuthProvider fehlt");
  return v;
}
