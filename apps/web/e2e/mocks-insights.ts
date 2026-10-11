import type { Page } from "@playwright/test";

const H = "HKQuantityTypeIdentifier";
export const FORM = {
  date: "2026-10-09", score: 72, previous_score: 65, note: "statistical_only",
  components: [
    { key: "resting_hr", type: `${H}RestingHeartRate`, value: 52, baseline: 55, delta_pct: -5.5, score: 66, better: true, worse: false, day: "2026-10-09" },
    { key: "hrv", type: `${H}HeartRateVariabilitySDNN`, value: 61, baseline: 50, delta_pct: 22, score: 80, better: true, worse: false, day: "2026-10-09" },
  ],
  signals: [{ metric: "resting_hr", direction: "down", z: -2.4 }],
};
export const WEEK = { week_start: "2026-09-28", week_end: "2026-10-04", steps_total: 63000, steps_avg: 9000, steps_prev_avg: 8000, sleep_avg_h: 7.5, resting_hr_avg: 56, resting_hr_prev: 58, workouts: 3, workout_minutes: 170 };
export const LOAD = {
  weeks: Array.from({ length: 12 }, (_, i) => ({ week: new Date(Date.UTC(2026, 6, 20 + i * 7)).toISOString().slice(0, 10), count: i % 4, minutes: 40 * (i % 4), distance_km: 5 * (i % 4), energy_kcal: 300 * (i % 4), load: 60 * (i % 4) })),
  acute_load: 180, chronic_load: 150, ratio: 1.2, status: "optimal", rest_days_7d: 3, method: "estimate",
};
export const CORR = { days: 90, items: [{ a: `${H}HeartRateVariabilitySDNN`, b: "virtual:sleep_asleep_h", lag: 0, r: 0.62, n: 58, p: 0.0001 }, { a: `${H}RestingHeartRate`, b: `${H}StepCount`, lag: 1, r: -0.45, n: 40, p: 0.01 }] };

export const CHECKUP = {
  date: "2026-10-09", note: "statistical_only",
  coverage: { metrics_total: 26, metrics_with_data: 9, metrics_evaluated: 7 },
  areas: [
    { area: "heart", status: "notice", metrics_checked: 2 }, { area: "recovery", status: "attention", metrics_checked: 1 },
    { area: "sleep", status: "ok", metrics_checked: 2 }, { area: "mobility", status: "no_data", metrics_checked: 0 },
  ],
  findings: [
    { id: "pattern:recovery_strain", area: "recovery", kind: "pattern", severity: "attention", metrics: ["resting_hr", "hrv"], types: [`${H}RestingHeartRate`, `${H}HeartRateVariabilitySDNN`],
      evidence: { count: 2, high_training_load: false, possible_illness: false }, advice: ["recovery_focus", "easy_day"], see_doctor: false },
    { id: "trend:resting_hr", area: "heart", kind: "trend_adverse", severity: "notice", metrics: ["resting_hr"], types: [`${H}RestingHeartRate`],
      evidence: { window_days: 7, recent: 64.9, baseline: 55.1, delta_pct: 17.8, z: 9.2, direction: "up", unit: "count/min" }, advice: ["easy_day", "sleep_more"], see_doctor: false },
    { id: "ref:spo2", area: "respiratory", kind: "reference_low", severity: "attention", metrics: ["spo2"], types: [`${H}OxygenSaturation`],
      evidence: { window_days: 7, value: 90, unit: "%", threshold: 94 }, advice: ["measure_again", "see_doctor"], see_doctor: true },
    { id: "trend:hrv", area: "heart", kind: "trend_favorable", severity: "positive", metrics: ["hrv"], types: [`${H}HeartRateVariabilitySDNN`],
      evidence: { window_days: 7, recent: 61, baseline: 50, delta_pct: 22, z: 3.1, direction: "up", unit: "ms" }, advice: ["keep_going"], see_doctor: false },
  ],
};

export interface InsightsMock { calls: { method: string; path: string; query: string; body?: unknown }[]; annotations: { id: string; day: string; title: string; note: string | null; color: string | null; created_at: string }[]; shared: unknown[] }

/** Zusätzliche Mocks für Tagesform, Wochenrückblick, Belastung, Zusammenhänge, Notizen und Familie. Registrieren NACH mockApi. */
export async function mockInsightsApi(page: Page, opts: { shared?: unknown[]; form?: unknown; checkup?: unknown } = {}): Promise<InsightsMock> {
  const m: InsightsMock = { calls: [], annotations: [], shared: opts.shared ?? [] };
  await page.route("**/api/v1/**", async (route) => {
    const url = new URL(route.request().url());
    const p = url.pathname.replace("/api/v1", "");
    const method = route.request().method();
    const ok = (body: unknown, status = 200) => route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
    if (p.startsWith("/insights/") || p.startsWith("/annotations") || p === "/sharing/shared-with-me") {
      m.calls.push({ method, path: p, query: url.search, body: route.request().postDataJSON?.() ?? undefined });
    }
    if (p === "/insights/daily-form") return ok(opts.form ?? FORM);
    if (p === "/insights/weekly-summary") return ok(WEEK);
    if (p === "/insights/training-load") return ok(LOAD);
    if (p === "/insights/correlations") return ok(CORR);
    if (p === "/insights/checkup") return ok(opts.checkup ?? CHECKUP);
    if (p === "/sharing/shared-with-me") return ok(m.shared);
    if (p === "/annotations" && method === "GET") return ok(m.annotations);
    if (p === "/annotations" && method === "POST") {
      const b = route.request().postDataJSON() as { day: string; title: string; note: string | null; color: string | null };
      const a = { id: `a${m.annotations.length + 1}`, ...b, created_at: "2026-10-09T10:00:00Z" };
      m.annotations.unshift(a);
      return ok(a, 201);
    }
    if (p.startsWith("/annotations/") && method === "DELETE") { m.annotations = m.annotations.filter((a) => a.id !== p.split("/")[2]); return route.fulfill({ status: 204 }); }
    if (p === "/analysis/correlation" && url.searchParams.get("bucket") === "day") {
      return ok({ a: url.searchParams.get("a"), b: url.searchParams.get("b"), n: 58, lag: 0, enough_data: true, pearson: 0.62, spearman: 0.6, p_value: 0.0001, note: "causation_warning", points: [{ x: 1, y: 2 }, { x: 2, y: 3 }, { x: 3, y: 5 }] });
    }
    return route.fallback();
  });
  return m;
}
