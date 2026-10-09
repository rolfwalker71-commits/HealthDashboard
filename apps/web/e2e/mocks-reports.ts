import type { Page, Route } from "@playwright/test";

const daily = (start: string, values: (number | null)[]): [string, number][] =>
  values.map((v, i) => [new Date(Date.parse(`${start}T00:00:00Z`) + i * 86_400_000).toISOString().slice(0, 10), v] as [string, number | null]).filter((x): x is [string, number] => x[1] !== null);
const gap = (days: number, have: number) => ({ period_days: days, days_with_data: have, missing_days: days - have, missing_dates: [] as string[] });

export const REPORT_DATA = {
  version: 1, kind: "weekly", period: { start: "2026-09-28", end: "2026-10-04", days: 7 }, previous_period: { start: "2026-09-21", end: "2026-09-27" },
  timezone: "Europe/Zurich", data_as_of: "2026-10-04T21:15:00Z",
  metrics: {
    steps: { total: 10000, avg_per_day: 2500, daily: daily("2026-09-28", [1000, 2000, 3000, null, 4000]), ...gap(7, 4) },
    active_energy: { total: null, avg_per_day: null, daily: [], ...gap(7, 0) },
    resting_hr: { mean: 61, min: 60, max: 62, daily: daily("2026-09-28", [60, null, null, 62]), ...gap(7, 2) },
    hrv: { mean: null, min: null, max: null, daily: [], ...gap(7, 0) },
    weight: { first: 80, last: 79, change: -1, mean: 79.5, daily: daily("2026-09-28", [80, null, null, null, null, null, 79]), ...gap(7, 2) },
    sleep: { nights: 3, avg_asleep_h: 7.1667, avg_efficiency: 88, regularity: 71, daily: daily("2026-09-28", [null, 7, 8, 6.5]), ...gap(7, 3) },
    workouts: { total: { count: 3, distance_km: 55, duration_min: 170, energy_kcal: 1700 }, by_sport: [
      { activity: "running", count: 2, distance_km: 15, duration_min: 80, energy_kcal: 900 }, { activity: "cycling", count: 1, distance_km: 40, duration_min: 90, energy_kcal: 800 }] },
    rings: { move_days: 2, exercise_days: 2, stand_days: 2, all_days: 1, ...gap(7, 3) },
  },
  trends: [
    { metric: "steps", current: 2500, previous: 2000, unit: "u.steps", change_pct: 25, direction: "up" },
    { metric: "active_energy", current: null, previous: null, unit: "u.kcal", change_pct: null, direction: null },
    { metric: "resting_hr", current: 61, previous: 61, unit: "u.bpm", change_pct: 0, direction: "flat" },
    { metric: "weight", current: 79.5, previous: 80.5, unit: "u.kg", change_pct: -1.2, direction: "down" },
  ],
  missing: [
    { metric: "steps", missing_days: 3, days_with_data: 4, period_days: 7, no_data: false },
    { metric: "hrv", missing_days: 7, days_with_data: 0, period_days: 7, no_data: true },
  ],
};

const summary = (id: string, title: string, kind = "weekly") => ({ id, kind, title, period_start: "2026-09-28", period_end: "2026-10-04", created_at: "2026-10-05T04:05:00Z", status: "ready", data_as_of: "2026-10-04T21:15:00Z", has_ai_comment: true, automatic: false });

export interface ReportsMock {
  reports: ReturnType<typeof summary>[];
  notifications: { id: string; kind: string; title: string; body: string; data: Record<string, unknown>; created_at: string; read_at: string | null }[];
  settings: { kind: string; enabled: boolean; push: boolean }[];
  schedules: { kind: string; enabled: boolean; include_ai: boolean }[];
  goals: { id: string; metric: string; period: string; target: number; comparison: string; enabled: boolean; created_at: string; value: number }[];
  calls: { method: string; path: string; body: unknown; auth: string | undefined }[];
}

const KINDS = ["sync_problem", "import_error", "report_ready", "goal_progress", "goal_achieved", "trend", "admin_message"];

/** Ergänzt `mockApi` um Berichte, Benachrichtigungen, Ziele und Push. Muss NACH mockApi aufgerufen werden (späte Routen gewinnen). */
export async function mockReportsApi(page: Page, opts: { goals?: ReportsMock["goals"]; widgetGoal?: boolean } = {}): Promise<ReportsMock> {
  const m: ReportsMock = {
    reports: [summary("r0", "Monatsbericht 01.09.2026 – 30.09.2026", "monthly")],
    notifications: [
      { id: "n1", kind: "report_ready", title: "Bericht fertig", body: "Dein Wochenbericht ist fertig.", data: { report_id: "r1" }, created_at: "2026-10-05T04:05:00Z", read_at: null },
      { id: "n2", kind: "trend", title: "Auffällige Entwicklung", body: "Dein 7-Tage-Mittel bei «Ruhepuls» liegt ungewöhnlich hoch im Vergleich zu deinen letzten Wochen. Das ist eine rein statistische Beobachtung und keine medizinische Beurteilung.", data: { metric: "resting_hr" }, created_at: "2026-10-06T05:40:00Z", read_at: null },
      { id: "n3", kind: "admin_message", title: "Wartung", body: "Morgen kurze Wartung.", data: {}, created_at: "2026-10-01T08:00:00Z", read_at: "2026-10-01T09:00:00Z" },
    ],
    settings: KINDS.map((kind) => ({ kind, enabled: true, push: true })),
    schedules: [{ kind: "weekly", enabled: false, include_ai: false }, { kind: "monthly", enabled: false, include_ai: false }],
    goals: opts.goals ?? [], calls: [],
  };
  const progress = (g: ReportsMock["goals"][number]) => ({
    id: g.id, metric: g.metric, period: g.period, target: g.target, comparison: g.comparison, enabled: g.enabled, created_at: g.created_at, unit: "count",
    current: { period_start: "2026-10-09", period_end: "2026-10-09", value: g.value, target: g.target, progress_pct: Math.min(100, Math.round((g.value / g.target) * 1000) / 10), achieved: g.value >= g.target, has_data: true },
    history: [8, 7, 6].map((n, i) => ({ period_start: `2026-10-0${n - 5}`, period_end: `2026-10-0${n - 5}`, value: 8000 + i * 3000, target: g.target, progress_pct: Math.min(100, (8000 + i * 3000) / g.target * 100), achieved: 8000 + i * 3000 >= g.target, has_data: true })),
  });

  await page.route("**/api/v1/**", async (route: Route) => {
    const req = route.request();
    const url = new URL(req.url());
    const p = url.pathname.replace("/api/v1", "");
    const method = req.method();
    const ok = (body: unknown, status = 200) => route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
    const mine = /^\/(reports|notifications|goals|push)/.test(p) || (opts.widgetGoal && p === "/dashboards");
    if (!mine) return route.fallback();
    let body: unknown = undefined;
    try { body = req.postDataJSON(); } catch { /* kein JSON */ }
    m.calls.push({ method, path: p, body, auth: req.headers()["authorization"] });

    if (p === "/dashboards" && method === "GET") {
      return ok([{ id: "d1", name: "Übersicht", position: 0, widgets: [{ id: "w9", kind: "goal", title: null, config: { goal_id: "g1" }, width: 1, height: 1, position: 0 }] }]);
    }
    // Berichte
    if (p === "/reports" && method === "POST") {
      const kind = (body as { kind: string }).kind;
      m.reports.unshift(summary("r1", kind === "weekly" ? "Wochenbericht 28.09.2026 – 04.10.2026" : "Bericht 01.09.2026 – 07.09.2026", kind));
      return ok({ ...m.reports[0], ai_comment: "Eine ruhige Woche.\n\nDie Schrittzahl lag über der Vorwoche.", data: REPORT_DATA }, 201);
    }
    if (p === "/reports" && method === "GET") return ok(m.reports);
    if (p === "/reports/schedules" && method === "GET") return ok({ schedules: m.schedules });
    if (p === "/reports/schedules" && method === "PUT") { m.schedules = (body as { schedules: ReportsMock["schedules"] }).schedules; return ok({ schedules: m.schedules }); }
    const rep = /^\/reports\/(r\d)(?:\/(pdf|csv|json))?$/.exec(p);
    if (rep) {
      const [, id, fmt] = rep;
      if (fmt) {
        const types = { pdf: "application/pdf", csv: "text/csv; charset=utf-8", json: "application/json" } as const;
        return route.fulfill({ status: 200, body: fmt === "pdf" ? "%PDF-1.4 test" : fmt === "csv" ? "﻿Datum;Schritte\r\n28.09.2026;1000\r\n" : "{}",
          headers: { "content-type": types[fmt as keyof typeof types], "content-disposition": `attachment; filename="bericht-2026-09-28_2026-10-04.${fmt}"` } });
      }
      if (method === "DELETE") { m.reports = m.reports.filter((r) => r.id !== id); return route.fulfill({ status: 204 }); }
      const s = m.reports.find((r) => r.id === id) ?? summary(id, "Bericht");
      return ok({ ...s, ai_comment: "Eine ruhige Woche.\n\nDie Schrittzahl lag über der Vorwoche.", data: REPORT_DATA });
    }
    // Benachrichtigungen
    if (p === "/notifications/unread-count") return ok({ count: m.notifications.filter((n) => !n.read_at).length });
    if (p === "/notifications/settings" && method === "GET") return ok({ kinds: m.settings, subscriptions: 0 });
    if (p === "/notifications/settings" && method === "PUT") { m.settings = (body as { kinds: ReportsMock["settings"] }).kinds; return ok({ kinds: m.settings, subscriptions: 0 }); }
    if (p === "/notifications/read-all") { m.notifications.forEach((n) => { n.read_at ??= "2026-10-09T12:00:00Z"; }); return ok({ count: 0 }); }
    if (p === "/notifications" && method === "GET") {
      const unread = url.searchParams.get("unread") === "true";
      return ok(m.notifications.filter((n) => !unread || !n.read_at).sort((a, b) => b.created_at.localeCompare(a.created_at)));
    }
    const note = /^\/notifications\/(n\d)(\/read)?$/.exec(p);
    if (note) {
      if (method === "DELETE") { m.notifications = m.notifications.filter((n) => n.id !== note[1]); return route.fulfill({ status: 204 }); }
      const n = m.notifications.find((x) => x.id === note[1])!;
      n.read_at ??= "2026-10-09T12:00:00Z";
      return ok(n);
    }
    // Ziele
    if (p === "/goals/progress") return ok(m.goals.map(progress));
    if (p === "/goals" && method === "GET") return ok(m.goals);
    if (p === "/goals" && method === "POST") {
      const b = body as { metric: string; period: string; target: number; comparison: string; enabled: boolean };
      const g = { id: `g${m.goals.length + 1}`, ...b, created_at: "2026-10-09T10:00:00Z", value: 6000 };
      m.goals.push(g);
      return ok(g, 201);
    }
    // Push
    if (p === "/push/vapid-public-key") return ok({ public_key: "BAEC_w" });
    if (p === "/push/test") return ok({ subscriptions: 0, delivered: 0 });
    return route.fallback();
  });
  return m;
}
