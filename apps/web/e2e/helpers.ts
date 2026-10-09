import type { Page } from "@playwright/test";

export const USER = { id: "u1", email: "rolf@example.com", display_name: "Rolf", role: "admin", locale: "de-CH", timezone: "Europe/Zurich", is_active: true, created_at: "2026-01-01T00:00:00Z" };
const H = "HKQuantityTypeIdentifier";
export const CATALOG = {
  version: 1,
  types: [
    { id: `${H}StepCount`, kind: "quantity", group: "activity", unit: "count", aggregation: "sum", sync: "sync", sensitive: false, name: { de: "Schritte", en: "Steps" } },
    { id: `${H}RestingHeartRate`, kind: "quantity", group: "heart", unit: "count/min", aggregation: "avg", sync: "sync", sensitive: false, name: { de: "Ruheherzfrequenz", en: "Resting heart rate" } },
    { id: `${H}BodyMass`, kind: "quantity", group: "body", unit: "kg", aggregation: "latest", sync: "sync", sensitive: false, name: { de: "Körpergewicht", en: "Body mass" } },
  ],
};
const day = (n: number) => { const d = new Date(); d.setDate(d.getDate() - n); return d.toISOString().slice(0, 10); };
export const series = (type: string, base: number) => ({
  type, unit: "count", aggregation: "sum", bucket: "day",
  points: [6, 5, 3, 2, 1, 0].map((n, i) => ({ bucket: day(n), count: 5, days: 1, sum: base + i * 100, min: base, max: base + 200, avg: base + i * 50, duration_s: null })),
});
export const DASHBOARD = {
  id: "d1", name: "Übersicht", position: 0,
  widgets: [
    { id: "w1", kind: "bar", title: null, config: { type: `${H}StepCount`, range: "30d", stat: "sum" }, width: 2, height: 1, position: 0 },
    { id: "w2", kind: "number", title: null, config: { type: `${H}BodyMass`, stat: "latest" }, width: 1, height: 1, position: 1 },
  ],
};

/** Simuliert die API; `authed` steuert, ob die Sitzung (Cookie) gültig ist. */
export async function mockApi(page: Page, opts: { authed?: boolean } = {}) {
  let authed = opts.authed ?? false;
  const calls: string[] = [];
  await page.route("**/api/v1/**", async (route) => {
    const url = new URL(route.request().url());
    const p = url.pathname.replace("/api/v1", "");
    calls.push(`${route.request().method()} ${p}`);
    const ok = (body: unknown, status = 200) => route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
    if (p === "/auth/web/refresh") return authed ? ok({ access_token: "T", expires_in: 900 }) : ok({ detail: "Nicht angemeldet." }, 401);
    if (p === "/auth/web/login") { authed = true; return ok({ access_token: "T", expires_in: 900 }); }
    if (p === "/auth/web/logout") { authed = false; return route.fulfill({ status: 204 }); }
    if (!authed) return ok({ detail: "Nicht angemeldet." }, 401);
    if (p === "/me") return ok(USER);
    if (p === "/sync/catalog") return ok(CATALOG);
    if (p === "/dashboards") return ok([DASHBOARD]);
    if (p === "/data/types") return ok([{ type: `${H}StepCount`, count: 900, first_at: "2025-01-01T00:00:00Z", last_at: "2026-10-09T10:00:00Z" }, { type: `${H}BodyMass`, count: 12, first_at: "2025-01-01T00:00:00Z", last_at: "2026-10-01T07:00:00Z" }]);
    if (p === "/data/series") return ok(series(url.searchParams.get("type")!, 4000));
    if (p === "/data/latest") return ok([{ type: `${H}BodyMass`, value: 78.4, unit: "kg", category_value: null, at: "2026-10-01T05:30:00Z", source_name: "Waage" }]);
    if (p === "/me/devices") return ok([{ id: "dev1", name: "iPhone von Rolf", platform: "ios", model: "iPhone17,1", app_version: "1.0", created_at: "2026-01-01T00:00:00Z", last_seen_at: "2026-10-09T10:00:00Z", revoked_at: null }]);
    if (p === "/me/sessions") return ok([]);
    return ok({ detail: `unmocked ${p}` }, 404);
  });
  return { calls };
}

export async function login(page: Page) {
  await page.goto("/login");
  await page.getByLabel("E-Mail").fill("rolf@example.com");
  await page.getByLabel("Passwort").fill("ein-langes-passwort");
  await page.getByRole("button", { name: "Anmelden" }).click();
}
