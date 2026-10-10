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
export const day = (n: number) => { const d = new Date(); d.setDate(d.getDate() - n); return d.toISOString().slice(0, 10); };
export const series = (type: string, base: number) => ({
  type, unit: "count", aggregation: "sum", bucket: "day",
  points: [6, 5, 3, 2, 1, 0].map((n, i) => ({ bucket: day(n), count: 5, days: 1, sum: base + i * 100, min: base, max: base + 200, avg: base + i * 50, duration_s: null })),
});
/** 40 Tage Beispielverlauf für Listen mit Verläufen (Sammelabruf). */
export const longSeries = (type: string, base: number) => ({
  type, unit: "count", aggregation: type.includes("StepCount") ? "sum" : "avg", bucket: "day",
  points: Array.from({ length: 40 }, (_, i) => 39 - i).map((n, i) => {
    const v = base + Math.sin(i / 3) * base * 0.08 + (i % 5) * base * 0.01;
    return { bucket: day(n), count: 5, days: 1, sum: v * 3, min: v * 0.9, max: v * 1.1, avg: v, duration_s: null };
  }),
});
export const ZONES = [1, 2, 3, 4, 5].map((z) => ({ zone: z, label: `Z${z}`, from_bpm: 90 + z * 10, to_bpm: z < 5 ? 100 + z * 10 : null, seconds: z * 60 }));
export const WORKOUTS = [
  { id: "w1", activity_type: 37, activity_name: "running", start_at: "2026-10-08T05:30:00Z", end_at: "2026-10-08T06:15:00Z", duration_s: 2700, distance_m: 8500, energy_kcal: 600, elevation_gain_m: 80, avg_hr: 150, max_hr: 175, indoor: false, source_name: "Apple Watch", has_route: true },
  { id: "w2", activity_type: 13, activity_name: "cycling", start_at: "2026-10-06T16:00:00Z", end_at: "2026-10-06T17:00:00Z", duration_s: 3600, distance_m: 25000, energy_kcal: 700, elevation_gain_m: 200, avg_hr: 140, max_hr: 165, indoor: false, source_name: "Apple Watch", has_route: false },
];
export const ROUTE = {
  distance_m: 8500, ascent_m: 80, descent_m: 78, bounds: [8, 47, 8.01, 47.02],
  profile: [0, 1, 2, 3].map((i) => ({ d: i * 1000, t: i * 300, alt: 400 + i * 5, speed: 3.3, hr: 140 + i * 5, lat: 47 + i * 0.005, lon: 8 + i * 0.002 })),
  splits: [{ km: 1, duration_s: 310, pace_s_per_km: 310, avg_hr: 145 }, { km: 2, duration_s: 300, pace_s_per_km: 300, avg_hr: 150 }],
  coordinates: [[8, 47], [8.002, 47.005], [8.004, 47.01], [8.006, 47.015]], start: [8, 47], end: [8.006, 47.015],
};
export const NIGHT = { date: "2026-10-09", source: "Apple Watch", bed_start: "2026-10-08T20:55:00Z", bed_end: "2026-10-09T05:10:00Z", sleep_start: "2026-10-08T21:10:00Z", wake: "2026-10-09T04:55:00Z",
  in_bed_s: 29700, asleep_s: 25800, awake_s: 1200, core_s: 14000, deep_s: 5000, rem_s: 6800, unspecified_s: 0, efficiency: 0.87, nap_s: 0 };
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
    if (p === "/data/sparklines") {
      const ts = (url.searchParams.get("types") ?? "").split(",").filter(Boolean);
      return ok(ts.map((t) => longSeries(t, t.includes("Heart") ? 58 : t.includes("BodyMass") ? 78 : 4000)));
    }
    if (p === "/data/latest") return ok([{ type: `${H}BodyMass`, value: 78.4, unit: "kg", category_value: null, at: "2026-10-01T05:30:00Z", source_name: "Waage" }]);
    if (p === "/config") return ok({ map: { tiles: [], attribution: "" } });
    if (p === "/workouts/summary") return ok({ group: "none", rows: [], totals: [{ activity: "running", count: 2, duration_s: 5400, distance_m: 15000, energy_kcal: 1000, ascent_m: 100 }] });
    if (p === "/workouts/compare") return ok({ max_hr: 190, items: WORKOUTS.map((w) => ({ workout: w, zones: ZONES, splits: [{ km: 1, duration_s: 300, pace_s_per_km: 300, avg_hr: 150 }], pace_s_per_km: 300, avg_speed_kmh: 12 })) });
    if (p === "/workouts") return ok(WORKOUTS);
    if (p === "/workouts/w1/route") return ok(ROUTE);
    if (/^\/workouts\/w\d$/.test(p)) return ok({ ...WORKOUTS[0], statistics: [], zones: ZONES, max_hr_setting: 190 });
    if (p === "/activity/rings") return ok([{ day: day(0), active_energy_kcal: 450, active_energy_goal: 500, exercise_min: 30, exercise_goal: 30, stand_hours: 10, stand_goal: 12 }]);
    if (p === "/sleep/nights") return ok({ nights: [NIGHT], summary: { nights: 1, avg_asleep_s: 25800, avg_efficiency: 0.9 }, regularity: { nights: 1, bedtime_sd_min: null, wake_sd_min: null, score: null } });
    if (p.startsWith("/sleep/nights/")) return ok({ ...NIGHT, avg_hr: 52, segments: [{ start: "2026-10-08T21:10:00Z", end: "2026-10-08T23:00:00Z", stage: 3 }, { start: "2026-10-08T23:00:00Z", end: "2026-10-09T00:00:00Z", stage: 4 }] });
    if (p === "/analysis/catalog") return ok([{ id: "virtual:sleep_asleep_h", name: { de: "Schlafdauer", en: "Time asleep" }, unit: "h", agg: "avg" }]);
    if (p === "/analysis/series") { const ts = url.searchParams.get("types")!.split(","); return ok({ bucket: "day", buckets: [day(2), day(1), day(0)], series: ts.map((t, i) => ({ type: t, stat: "avg", unit: i ? "h" : "count", values: [1, null, 3 + i] })) }); }
    if (p === "/analysis/stats") return ok({ type: "x", stat: "avg", n: 2, min: 1, max: 4, mean: 2.5, median: 2.5, sum: 5, stddev: 1.5, trend_slope_per_interval: 1.5, trend_total_change: 3, trend_r2: 1, half_change_ratio: 0.5, intervals_with_data: 2, first: day(2), last: day(0) });
    if (p === "/analysis/correlation") return ok({ a: "x", b: "y", n: 10, lag: 0, enough_data: true, pearson: 0.82, spearman: 0.8, p_value: 0.0004, note: "causation_warning", points: [{ x: 1, y: 2 }, { x: 2, y: 3 }, { x: 3, y: 5 }] });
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
