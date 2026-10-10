import { expect, test } from "@playwright/test";
import { mockApi } from "./helpers";
import { mockInsightsApi } from "./mocks-insights";
import { mockAi } from "./mocks-ai";

const H = "HKQuantityTypeIdentifier";

test("Kategorie erklären: Fly-in mit Text aus dem Lexikon und enthaltenen Messwerten", async ({ page }) => {
  await mockApi(page, { authed: true });
  await page.goto("/gesundheit");
  await page.getByRole("button", { name: "Erklärung zu «Aktivität»" }).click();
  const panel = page.getByRole("dialog", { name: "Aktivität" });
  await expect(panel.getByText("So liest du die Verläufe")).toBeVisible();
  await expect(panel.getByText("Das gehört dazu")).toBeVisible();
  // aus der Kategorie direkt zum Messwert und zurück
  await panel.getByRole("button", { name: /Schritte/ }).first().click();
  await expect(page.getByRole("dialog", { name: "Schritte" })).toBeVisible();
  await page.getByRole("button", { name: "Zurück" }).click();
  await expect(page.getByRole("dialog", { name: "Aktivität" })).toBeVisible();
});

test("Coach: Zustimmung, Startfrage mit Persona und Kontext", async ({ page }) => {
  await mockApi(page, { authed: true });
  await mockInsightsApi(page);
  const ai = await mockAi(page, { enabled: true, general: false });
  await page.goto("/");
  await page.getByRole("button", { name: "Coach öffnen" }).click();
  const panel = page.getByRole("dialog", { name: "Coach" });
  await expect(panel.getByRole("heading", { name: "KI-Assistent aktivieren?" })).toBeVisible();
  await panel.getByLabel(/Ich habe das gelesen/).check();
  await panel.getByRole("button", { name: "Zustimmen und starten" }).click();
  await panel.getByRole("button", { name: "Wie steht es heute um meine Form?" }).click();
  await expect(panel.getByText("1’250 km")).toBeVisible();
  expect(ai.bodies["POST /ai/conversations/c1/messages"]).toMatchObject({ persona: "coach", context: { screen: "dashboard" } });
});

test("Messwert: «Coach fragen» stellt die Frage mit Messgrösse als Kontext", async ({ page }) => {
  await mockApi(page, { authed: true });
  const ai = await mockAi(page, { enabled: true, general: true });
  await page.goto("/gesundheit");
  await page.getByRole("button", { name: "Schritte im Detail öffnen" }).click();
  await page.getByRole("dialog", { name: "Schritte" }).getByRole("button", { name: "Coach fragen" }).click();
  const coach = page.getByRole("dialog", { name: "Coach" });
  await expect(coach.getByText("Du schaust gerade: Schritte")).toBeVisible();
  await expect(coach.getByText(/Was bedeutet «Schritte»/).first()).toBeVisible();
  expect(ai.bodies["POST /ai/conversations/c1/messages"]).toMatchObject({ persona: "coach", context: { metric: `${H}StepCount`, screen: "metric" } });
});

test("Coach ohne eingerichtete KI erklärt, warum er nicht antwortet", async ({ page }) => {
  await mockApi(page, { authed: true });
  await mockInsightsApi(page);
  await mockAi(page, { enabled: false });
  await page.goto("/");
  await expect(page.getByRole("region", { name: "Coach" })).toHaveCount(0); // Kachel nur bei aktiver KI
  await page.getByRole("button", { name: "Coach öffnen" }).click();
  await expect(page.getByRole("dialog", { name: "Coach" }).getByText("Der Coach ist noch nicht eingerichtet")).toBeVisible();
});
