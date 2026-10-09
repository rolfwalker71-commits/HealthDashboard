import { ApiError, api, clearToken, refreshAccess, setSessionLostHandler, webLogin } from "./api";

type Call = { url: string; init?: RequestInit };
function mockFetch(handler: (url: string, init?: RequestInit) => Response | Promise<Response>) {
  const calls: Call[] = [];
  vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => { calls.push({ url, init }); return handler(url, init); }));
  return calls;
}
const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });

afterEach(() => { vi.unstubAllGlobals(); clearToken(); setSessionLostHandler(null); });

describe("API-Client", () => {
  it("sendet den CSRF-Header und legt nie Tokens im localStorage ab", async () => {
    const calls = mockFetch((u) => (u.endsWith("/auth/web/login") ? json({ access_token: "AT", expires_in: 900 }) : json({ ok: 1 })));
    await webLogin("a@example.com", "pw");
    await api("/me");
    expect((calls[0].init!.headers as Record<string, string>)["X-Requested-With"]).toBe("health-web");
    expect((calls[1].init!.headers as Record<string, string>).Authorization).toBe("Bearer AT");
    expect(JSON.stringify({ ...localStorage })).not.toContain("AT");
    expect(localStorage.length).toBe(0);
  });

  it("erneuert das Token bei 401 genau einmal und wiederholt die Anfrage", async () => {
    let first = true;
    const calls = mockFetch((u) => {
      if (u.endsWith("/auth/web/refresh")) return json({ access_token: "NEW" });
      if (first) { first = false; return json({ detail: "x" }, 401); }
      return json({ id: 1 });
    });
    expect(await api("/me")).toEqual({ id: 1 });
    expect(calls.map((c) => c.url)).toEqual(["/api/v1/me", "/api/v1/auth/web/refresh", "/api/v1/me"]);
  });

  it("fasst parallele Erneuerungen zu einer Anfrage zusammen", async () => {
    const calls = mockFetch(async () => { await new Promise((r) => setTimeout(r, 10)); return json({ access_token: "T" }); });
    await Promise.all([refreshAccess(), refreshAccess(), refreshAccess()]);
    expect(calls.length).toBe(1);
  });

  it("meldet Sitzungsende, wenn die Erneuerung scheitert", async () => {
    const lost = vi.fn();
    setSessionLostHandler(lost);
    mockFetch((u) => (u.endsWith("/refresh") ? json({ detail: "no" }, 401) : json({ detail: "Nicht angemeldet." }, 401)));
    await expect(api("/me")).rejects.toMatchObject({ status: 401 });
    expect(lost).toHaveBeenCalledOnce();
  });

  it("liefert verständliche Fehlermeldungen des Servers", async () => {
    mockFetch(() => json({ detail: "Das Passwort muss mindestens 12 Zeichen lang sein." }, 422));
    await expect(api("/x", { body: {}, auth: false })).rejects.toThrow(ApiError);
    await expect(api("/x", { body: {}, auth: false })).rejects.toThrow(/12 Zeichen/);
  });
});

import { getViewAs, setViewAs, withOwner } from "./api";

describe("Ansicht freigegebener Daten", () => {
  afterEach(() => setViewAs(null));
  it("hängt owner nur an lesende Datenpfade und nur bei aktiver Fremdansicht", () => {
    expect(withOwner("/data/types")).toBe("/data/types");
    setViewAs("abc");
    expect(getViewAs()).toBe("abc");
    expect(withOwner("/data/series?type=x")).toBe("/data/series?type=x&owner=abc");
    expect(withOwner("/workouts?limit=5")).toBe("/workouts?limit=5&owner=abc");
    expect(withOwner("/sleep/nights?from=a")).toBe("/sleep/nights?from=a&owner=abc");
    expect(withOwner("/analysis/export?types=x")).toBe("/analysis/export?types=x&owner=abc");
    for (const own of ["/me", "/me/devices", "/dashboards", "/sync/status", "/me/preferences", "/sharing/grants", "/data/rebuild"]) expect(withOwner(own)).toBe(own);
  });
  it("sendet owner bei GET, aber nie bei POST", async () => {
    const calls: string[] = [];
    vi.stubGlobal("fetch", vi.fn(async (u: string) => { calls.push(u); return new Response("{}", { status: 200 }); }));
    setViewAs("abc");
    await api("/data/types");
    await api("/data/rebuild", { method: "POST" });
    expect(calls).toEqual(["/api/v1/data/types?owner=abc", "/api/v1/data/rebuild"]);
    vi.unstubAllGlobals();
  });
});
