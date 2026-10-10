import { expect, test } from "@playwright/test";
import { day, mockApi } from "./helpers";
import { mockInsightsApi } from "./mocks-insights";

test("Dashboard: «Heute» zeigt Schritte, Schlaf, Gewicht und Ringe neben dem Wochenrückblick", async ({ page }) => {
  await mockApi(page, { authed: true });
  await mockInsightsApi(page);
  // Schlaf: zehn Nächte, die letzte gestern (das Datum der gemeinsamen Beispielnacht ist fest und würde veralten)
  await page.route("**/api/v1/sleep/nights?*", (r) => r.fulfill({
    status: 200, contentType: "application/json",
    body: JSON.stringify({
      nights: Array.from({ length: 10 }, (_, i) => ({ date: day(10 - i), asleep_s: 23_400 + (i % 3) * 600, in_bed_s: 27_000, awake_s: 1_200, core_s: 14_000, deep_s: 5_000, rem_s: 6_000, unspecified_s: 0, efficiency: 0.87, nap_s: 0,
        source: "Apple Watch", bed_start: null, bed_end: null, sleep_start: null, wake: null })),
      summary: { nights: 10, avg_asleep_s: 24_000, avg_efficiency: 0.87 }, regularity: { nights: 10, bedtime_sd_min: null, wake_sd_min: null, score: null },
    }),
  }));
  await page.goto("/");
  const today = page.getByRole("region", { name: "Heute" });
  await expect(today.getByText("Schritte", { exact: true })).toBeVisible();
  await expect(today.getByText("Körpergewicht")).toBeVisible();
  await expect(today.getByText("Letzte Nacht")).toBeVisible();
  await expect(today.getByText("Aktivitätsringe")).toBeVisible();
  // Kachel öffnet das Fly-in mit den Details
  await today.getByRole("button", { name: "Schritte im Detail öffnen" }).click();
  await expect(page.getByRole("dialog", { name: "Schritte" })).toBeVisible();
  await page.keyboard.press("Escape");
  // Schlaf führt zur Schlafseite
  await today.getByRole("link", { name: /Schlaf/ }).click();
  await expect(page).toHaveURL(/\/gesundheit\/schlaf$/);
});
