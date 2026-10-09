import { expect, test } from "@playwright/test";
import { mockApi } from "./helpers";

test("Aktivitäten: Liste, Filter, Summen und Aktivitätsringe", async ({ page }) => {
  await mockApi(page, { authed: true });
  await page.goto("/aktivitaeten");
  await expect(page.getByRole("heading", { name: "Aktivitäten" })).toBeVisible();
  await expect(page.getByRole("link", { name: /Laufen/ })).toBeVisible();
  await expect(page.getByRole("link", { name: /Radfahren/ })).toBeVisible();
  await expect(page.getByText("8.5 km")).toBeVisible();
  await expect(page.getByText("08.10.2026 07:30")).toBeVisible();
  await expect(page.getByRole("img", { name: /Bewegen: 450/ })).toBeVisible();
  await expect(page.getByText("GPS-Route")).toBeVisible();
});

test("Workout-Detail: Strecke mit Karte, Profilen, Splits und Pulszonen", async ({ page }) => {
  await mockApi(page, { authed: true });
  await page.goto("/aktivitaeten/w1");
  await expect(page.getByRole("heading", { name: "Laufen" })).toBeVisible();
  await expect(page.getByText("5:18/km")).toBeVisible();
  await expect(page.getByRole("heading", { name: "Strecke" })).toBeVisible();
  await expect(page.getByRole("region", { name: "Karte der Strecke" }).or(page.getByText("Die Karte kann auf diesem Gerät nicht angezeigt werden."))).toBeVisible();
  await expect(page.getByRole("img", { name: "Höhenprofil" })).toBeVisible();
  await expect(page.getByRole("img", { name: "Puls entlang der Strecke" })).toBeVisible();
  await expect(page.getByRole("table")).toContainText("5:10/km");
  await expect(page.getByRole("img", { name: "Pulszonen" })).toBeVisible();
});

test("Workouts auswählen und vergleichen", async ({ page }) => {
  await mockApi(page, { authed: true });
  await page.goto("/aktivitaeten");
  await page.getByLabel("Laufen zum Vergleich auswählen").check();
  await page.getByLabel("Radfahren zum Vergleich auswählen").check();
  await page.getByRole("button", { name: "2 vergleichen" }).click();
  await expect(page.getByRole("heading", { name: "Workouts vergleichen" })).toBeVisible();
  await expect(page.getByRole("table")).toContainText("Distanz");
});

test("Schlaf: Übersicht und Nacht-Detail", async ({ page }) => {
  await mockApi(page, { authed: true });
  await page.goto("/gesundheit/schlaf");
  await expect(page.getByRole("heading", { name: "Schlaf" })).toBeVisible();
  await expect(page.getByText("7 h 10 min").first()).toBeVisible();
  await page.getByRole("link", { name: /09\.10\.2026/ }).click();
  await expect(page.getByRole("heading", { name: /Nacht auf/ })).toBeVisible();
  await expect(page.getByText("Ø Puls im Schlaf")).toBeVisible();
  await expect(page.getByRole("img", { name: "Schlafphasen" })).toBeVisible();
});

test("Analysen: Reihen kombinieren, Statistik, Korrelation mit Hinweis auf Kausalität", async ({ page }) => {
  await mockApi(page, { authed: true });
  await page.goto("/analysen");
  await expect(page.getByText("Wähle eine oder mehrere Messreihen")).toBeVisible();
  const select = page.getByLabel("Reihe hinzufügen");
  await expect(select.locator("option", { hasText: "Schritte" })).toHaveCount(1);
  await select.selectOption({ label: "Schritte" });
  await select.selectOption({ label: "Schlafdauer (abgeleitet)" });
  await expect(page.getByRole("img", { name: "Diagramm mit 2 Messreihen" })).toBeVisible();
  await expect(page.getByText("Mittelwert").first()).toBeVisible();
  await expect(page.getByText("0.82")).toBeVisible();
  await expect(page.getByRole("note")).toContainText("kein Beweis für eine Ursache");
  await expect(page.getByRole("button", { name: "CSV" })).toBeVisible();
});

test("Dashboard-Widgets für Ringe, Schlaf und Workouts lassen sich hinzufügen", async ({ page }) => {
  await mockApi(page, { authed: true });
  await page.route("**/api/v1/dashboards/d1", (r) => r.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ id: "d1", name: "Übersicht", position: 0, widgets: [] }) }));
  await page.goto("/");
  await page.getByRole("button", { name: "Bearbeiten" }).click();
  for (const kind of ["Aktivitätsringe", "Schlaf", "Workouts"]) {
    await page.getByRole("button", { name: "Widget hinzufügen" }).click();
    const dlg = page.getByRole("dialog");
    await dlg.getByRole("button", { name: kind, exact: true }).click();
    await dlg.getByRole("button", { name: "Hinzufügen" }).click();
  }
  await expect(page.getByText("Bewegen:").first()).toBeVisible();
  await expect(page.getByText("7 h 10 min").first()).toBeVisible();
  await expect(page.getByRole("link", { name: /Laufen/ })).toBeVisible();
});
