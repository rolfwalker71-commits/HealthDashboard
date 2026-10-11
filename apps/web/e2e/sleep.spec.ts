import { expect, test } from "@playwright/test";
import { mockApi } from "./helpers";

test("Nachtansicht: Schlafphasen werden als Balken gezeichnet, mit Zeilen je Phase und Uhrzeiten", async ({ page }) => {
  await mockApi(page, { authed: true });
  await page.goto("/gesundheit/schlaf/2026-10-09");
  const chart = page.getByRole("img", { name: "Schlafphasen" });
  await expect(chart).toBeVisible();
  await expect(chart.locator("rect[data-stage]")).toHaveCount(2);
  await expect(chart.locator('rect[data-stage="3"]')).toBeVisible(); // Kernschlaf
  await expect(chart.locator('rect[data-stage="4"]')).toBeVisible(); // Tiefschlaf
  const box = await chart.locator('rect[data-stage="3"]').boundingBox();
  expect(box!.width).toBeGreaterThan(20);
  await expect(chart.locator("li", { hasText: "Kernschlaf" })).toBeVisible();
  await expect(chart.locator("line[data-connector]")).toHaveCount(1); // Linie vom Kern- zum Tiefschlaf
  await expect(chart.locator("title").first()).toHaveText(/Kernschlaf \d\d:\d\d–\d\d:\d\d \(1 h 50 min\)/);
});

test("Nachtansicht ohne Phasen meldet das, statt eine leere Fläche zu zeigen", async ({ page }) => {
  await mockApi(page, { authed: true });
  await page.route("**/api/v1/sleep/nights/2026-10-09", (r) => r.fulfill({
    status: 200, contentType: "application/json",
    body: JSON.stringify({ date: "2026-10-09", source: "Uhr", bed_start: null, bed_end: null, sleep_start: null, wake: null, in_bed_s: 0, asleep_s: 0,
      awake_s: 0, core_s: 0, deep_s: 0, rem_s: 0, unspecified_s: 0, efficiency: null, nap_s: 0, segments: [] }),
  }));
  await page.goto("/gesundheit/schlaf/2026-10-09");
  await expect(page.getByText("Für diese Nacht liegen keine Schlafphasen vor.")).toBeVisible();
});
