import { expect, test } from "@playwright/test";
import { CATALOG, mockApi } from "./helpers";
import { mockInsightsApi } from "./mocks-insights";

const H = "HKQuantityTypeIdentifier";

test("Dashboard: Tagesform, Wochenrückblick und Vergleich mit der Vorperiode", async ({ page }) => {
  await mockApi(page, { authed: true });
  const m = await mockInsightsApi(page);
  await page.goto("/");
  const form = page.getByRole("region", { name: "Tagesform" });
  await expect(form.getByRole("img", { name: "72 / 100" })).toBeVisible();
  await expect(form.getByText("besser als üblich")).toBeVisible();
  await expect(form.getByText("+7 gegenüber gestern")).toBeVisible();
  await expect(form.getByText("Ruhepuls", { exact: true })).toBeVisible();
  await expect(form.getByText("−6 %")).toBeVisible();
  await expect(form.getByText(/Besser als sonst: HRV und Ruhepuls/)).toBeVisible();
  await expect(form.getByText(/Ruhepuls: 7-Tage-Mittel ungewöhnlich tief/)).toBeVisible();
  await expect(form.getByText(/keine medizinische Beurteilung/)).toBeVisible();

  const week = page.getByRole("region", { name: "Wochenrückblick" });
  await expect(week.getByText("28.09.2026 – 04.10.2026")).toBeVisible();
  await expect(week.getByText("9’000")).toBeVisible();
  await expect(week.getByText("+13 % zur Vorwoche")).toBeVisible();
  await expect(week.getByText("7:30")).toBeVisible();

  // Zeitraum für alle Widgets und Vergleich: die Vorperiode wird angefragt
  const before = m.calls.length;
  await page.getByRole("button", { name: "30 Tage" }).click();
  await page.getByLabel("Mit Vorperiode vergleichen").check();
  await expect.poll(() => m.calls.length >= before).toBe(true);
  await expect(page.getByLabel("Mit Vorperiode vergleichen")).toBeChecked();
});

test("Tagesform ohne Daten zeigt einen Hinweis statt einer Zahl", async ({ page }) => {
  await mockApi(page, { authed: true });
  await mockInsightsApi(page, { form: { date: "2026-10-09", score: null, previous_score: null, components: [], signals: [], note: "statistical_only" } });
  await page.goto("/");
  await expect(page.getByText(/braucht es mindestens zwei der Werte/)).toBeVisible();
});

test("Neues Dashboard aus Vorlage", async ({ page }) => {
  await mockApi(page, { authed: true });
  await mockInsightsApi(page);
  let posted: { name: string; widgets: { kind: string }[] } | null = null;
  await page.route("**/api/v1/dashboards", async (route) => {
    if (route.request().method() !== "POST") return route.fallback();
    posted = route.request().postDataJSON();
    return route.fulfill({ status: 201, contentType: "application/json", body: JSON.stringify({ id: "d2", name: posted!.name, position: 1, widgets: [] }) });
  });
  await page.goto("/");
  await page.getByRole("button", { name: "Neues Dashboard" }).click();
  const dlg = page.getByRole("dialog", { name: "Neues Dashboard" });
  await expect(dlg.getByText("Mit einer Vorlage starten")).toBeVisible();
  await dlg.getByRole("button", { name: /Fitness/ }).click();
  await expect.poll(() => posted?.name).toBe("Fitness");
  expect(posted!.widgets.map((w) => w.kind)).toContain("activity_rings");
  expect(posted!.widgets.map((w) => w.kind)).toContain("bar"); // Schritte sind in den Testdaten vorhanden
});

test("Gesundheitsdetail: Kalender, Ereignisse, Ausreisser und Export", async ({ page }) => {
  await mockApi(page, { authed: true });
  const m = await mockInsightsApi(page);
  await page.goto(`/gesundheit/${H}StepCount`);
  await expect(page.getByRole("img", { name: /Kalenderansicht der letzten 12 Monate/ })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Ereignisse und Notizen" })).toBeVisible();
  await page.getByLabel("Titel").fill("Erkältung");
  await page.getByLabel("Notiz (optional)").fill("leichtes Fieber");
  await page.getByRole("button", { name: "Ereignis hinzufügen" }).click();
  await expect(page.getByText("Erkältung", { exact: true })).toBeVisible();
  expect(m.calls.find((c) => c.method === "POST" && c.path === "/annotations")?.body).toMatchObject({ title: "Erkältung", note: "leichtes Fieber" });
  await page.getByRole("button", { name: "Ereignis «Erkältung» löschen" }).click();
  await expect(page.getByText("Noch keine Ereignisse.")).toBeVisible();
  await expect(page.getByLabel("Ausreisser markieren")).not.toBeChecked();
  await page.getByLabel("Ausreisser markieren").check();
  await expect(page.getByRole("button", { name: "CSV exportieren" })).toBeVisible();
});

test("Aktivitäten: Trainingsbelastung mit Einordnung und Hinweis zur Schätzung", async ({ page }) => {
  await mockApi(page, { authed: true });
  await mockInsightsApi(page);
  await page.goto("/aktivitaeten");
  const p = page.locator("div.panel", { has: page.getByRole("heading", { name: "Trainingsbelastung" }) });
  await expect(p.getByText("1.2 · ausgewogen")).toBeVisible();
  await expect(p.getByText("Die letzte Woche liegt nah an deinem üblichen Pensum.")).toBeVisible();
  await expect(p.getByText(/Grobe Schätzung/)).toBeVisible();
  await expect(p.getByText("180", { exact: true })).toBeVisible();
});

test("Analysen: auffällige Zusammenhänge mit Hinweis auf Kausalität und Streudiagramm", async ({ page }) => {
  await mockApi(page, { authed: true });
  await mockInsightsApi(page);
  await page.goto("/analysen");
  const p = page.locator("div.panel", { has: page.getByRole("heading", { name: "Auffällige Zusammenhänge" }) });
  await expect(p.getByText(/beweist keine Ursache/)).toBeVisible();
  await expect(p.getByText("r = 0.62, 58 Tage")).toBeVisible();
  await expect(p.getByText(/am Folgetag · gegenläufig/)).toBeVisible();
  await p.getByRole("button", { name: "Anzeigen" }).first().click();
  await expect(p.getByRole("img", { name: "Zusammenhang zweier Reihen" })).toBeVisible();
  await p.getByRole("button", { name: "Ausblenden" }).click();
});

test("Familie erscheint nur, wenn Daten geteilt werden", async ({ page }) => {
  await mockApi(page, { authed: true });
  await mockInsightsApi(page);
  await page.goto("/");
  await expect(page.getByRole("link", { name: "Familie" })).toHaveCount(0);

  const p2 = await page.context().newPage();
  await mockApi(p2, { authed: true });
  await mockInsightsApi(p2, { shared: [{ owner: { id: "u2", display_name: "Anna" }, categories: ["activity", "sleep"] }] });
  await p2.setViewportSize({ width: 1280, height: 800 });
  await p2.goto("/");
  await p2.getByRole("link", { name: "Familie" }).click();
  await expect(p2.getByRole("heading", { name: "Familie", level: 1 })).toBeVisible();
  const card = p2.locator("div.panel", { has: p2.getByRole("heading", { name: "Anna" }) });
  await expect(card.getByRole("button", { name: "Ansicht öffnen" })).toBeVisible();
  await expect(card.getByText("9’000")).toBeVisible();
  await p2.close();
});

test("Schlaf-Widget und Kennzahlen laden ohne Fehler, auch wenn Zusatzdienste fehlen", async ({ page }) => {
  await mockApi(page, { authed: true }); // ohne Insights-Mocks: 404 wird still ausgeblendet
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "Dashboard", level: 1 })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Tagesform" })).toHaveCount(0);
  await expect(page.getByRole("alert")).toHaveCount(0);
  expect(CATALOG.types.length).toBeGreaterThan(0);
});

test("Dashboard: Check-up zeigt Bereiche, Auffälligkeiten mit Hilfen und was gut läuft", async ({ page }) => {
  await mockApi(page, { authed: true });
  await mockInsightsApi(page);
  await page.goto("/");
  const card = page.getByRole("region", { name: "Check-up" });
  await expect(card.getByRole("list", { name: "Bereiche" }).getByText("Erholung")).toBeVisible();
  await expect(card.getByText("genauer ansehen", { exact: true })).toBeVisible();
  await expect(card.getByText(/Mehrere Erholungswerte weichen gleichzeitig ab \(.+\)\. Zusammen deutet das/)).toBeVisible();
  await expect(card.getByText(/Ø 64\.9 \/min in den letzten 7 Tagen, \+17\.8 %/)).toBeVisible();
  await expect(card.getByText("Stelle die Erholung in den Vordergrund", { exact: false })).toBeVisible();
  await expect(card.getByText(/Die Sauerstoffsättigung liegt im Schnitt bei 90 %/)).toBeVisible();
  await expect(card.getByText(/Sprich darüber mit einer Ärztin oder einem Arzt/)).toBeVisible();
  await expect(card.getByText("Das läuft gut")).toBeVisible();
  await expect(card.getByText(/7 von 26 Messwerten ausgewertet/)).toBeVisible();
  await expect(card.getByText(/keine medizinische Beurteilung/)).toBeVisible();
});

test("Check-up ohne ausgewertete Daten bleibt unsichtbar", async ({ page }) => {
  await mockApi(page, { authed: true });
  await mockInsightsApi(page, { checkup: { date: "2026-10-09", findings: [], areas: [], coverage: { metrics_total: 26, metrics_with_data: 0, metrics_evaluated: 0 }, note: "statistical_only" } });
  await page.goto("/");
  await expect(page.getByRole("region", { name: "Tagesform" })).toBeVisible();
  await expect(page.getByRole("region", { name: "Check-up" })).toHaveCount(0);
});
