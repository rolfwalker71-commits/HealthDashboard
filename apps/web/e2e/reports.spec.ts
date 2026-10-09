import { expect, test } from "@playwright/test";
import { mockApi } from "./helpers";
import { mockReportsApi } from "./mocks-reports";

test("Bericht erstellen, ansehen und herunterladen", async ({ page }) => {
  await mockApi(page, { authed: true });
  const m = await mockReportsApi(page);
  await page.goto("/berichte");
  await expect(page.getByRole("heading", { name: "Berichte", level: 1 })).toBeVisible();
  await expect(page.getByRole("link", { name: /Monatsbericht 01.09.2026/ })).toBeVisible();

  await page.getByRole("button", { name: "Bericht erstellen" }).click();
  await expect(page).toHaveURL(/\/berichte\/r1$/);
  await expect(page.getByRole("heading", { name: "Wochenbericht 28.09.2026 – 04.10.2026", level: 1 })).toBeVisible();
  expect(m.calls.find((c) => c.method === "POST" && c.path === "/reports")?.body).toEqual({ kind: "weekly", include_ai: false });

  // Kopf: Zeitraum, Datenstand in Benutzerzeitzone, Hinweis
  await expect(page.getByText("28.09.2026 – 04.10.2026 (Tage: 7)")).toBeVisible();
  await expect(page.getByText("04.10.2026 23:15")).toBeVisible();
  await expect(page.getByText(/keine medizinische Beurteilung/).first()).toBeVisible();
  // Kennzahlen im Schweizer Zahlenformat
  await expect(page.getByText("10’000")).toBeVisible();
  await expect(page.getByText("Daten an 4 von 7 Tagen").first()).toBeVisible();
  // Trends: Richtung als Text, Vorzeichen, fehlender Vergleich als Strich
  await expect(page.getByRole("row", { name: /Schritte.*\+25 %.*höher/ })).toBeVisible();
  await expect(page.getByRole("row", { name: /Gewicht.*-1.2 %.*tiefer/ })).toBeVisible();
  // Hinweise auf fehlende Daten
  await expect(page.getByText(/Schritte: an 3 von 7 Tagen ohne Messung/)).toBeVisible();
  await expect(page.getByText("HRV: im ganzen Zeitraum keine Daten.")).toBeVisible();
  // Workouts und Ringe
  await expect(page.getByRole("row", { name: /Laufen.*2.*15 km/ })).toBeVisible();
  await expect(page.getByText("1 von 3 Tagen")).toBeVisible();
  // Diagramme (ECharts) und KI-Kommentar
  await expect(page.getByRole("img", { name: /Schritte pro Tag, 28.09.2026 bis 04.10.2026/ })).toBeVisible();
  await expect(page.getByRole("heading", { name: "KI-Kommentar" })).toBeVisible();
  await expect(page.getByText("Eine ruhige Woche.")).toBeVisible();

  // Downloads mit Auth-Header
  for (const [fmt, name] of [["PDF", /\.pdf$/], ["CSV", /\.csv$/], ["JSON", /\.json$/]] as const) {
    const [dl] = await Promise.all([page.waitForEvent("download"), page.getByRole("button", { name: `${fmt} herunterladen` }).click()]);
    expect(dl.suggestedFilename()).toMatch(name);
  }
  const pdfCall = m.calls.find((c) => c.path === "/reports/r1/pdf");
  expect(pdfCall?.auth).toBe("Bearer T");
});

test("Bericht mit eigenem Zeitraum: Prüfung der Eingaben und Löschen", async ({ page }) => {
  await mockApi(page, { authed: true });
  const m = await mockReportsApi(page);
  await page.goto("/berichte");
  await page.getByRole("button", { name: "Eigener Zeitraum" }).click();
  await page.getByLabel("Von").fill("2026-09-10");
  await page.getByLabel("Bis").fill("2026-09-01");
  await expect(page.getByRole("alert")).toHaveText("Das Ende darf nicht vor dem Start liegen.");
  await expect(page.getByRole("button", { name: "Bericht erstellen" })).toBeDisabled();
  await page.getByLabel("Von").fill("2025-01-01");
  await page.getByLabel("Bis").fill("2026-09-01");
  await expect(page.getByRole("alert")).toHaveText("Der Zeitraum darf höchstens 400 Tage umfassen.");
  await page.getByLabel("Von").fill("2026-09-01");
  await page.getByLabel("Bis").fill("2026-09-07");
  await page.getByRole("form", { name: "Neuen Bericht erstellen" }).getByRole("checkbox", { name: /KI-Kommentar hinzufügen/ }).check();
  await page.getByRole("button", { name: "Bericht erstellen" }).click();
  await expect(page).toHaveURL(/\/berichte\/r1$/);
  expect(m.calls.find((c) => c.method === "POST" && c.path === "/reports")?.body).toEqual({ kind: "custom", include_ai: true, start: "2026-09-01", end: "2026-09-07" });
  page.once("dialog", (d) => void d.accept());
  await page.getByRole("button", { name: "Bericht löschen" }).click();
  await expect(page).toHaveURL(/\/berichte$/);
  expect(m.calls.some((c) => c.method === "DELETE" && c.path === "/reports/r1")).toBe(true);
});

test("Zeitplan für automatische Berichte", async ({ page }) => {
  await mockApi(page, { authed: true });
  const m = await mockReportsApi(page);
  await page.goto("/berichte");
  await page.getByRole("checkbox", { name: /Automatisch erstellen/ }).first().check();
  await expect.poll(() => m.schedules[0]).toEqual({ kind: "weekly", enabled: true, include_ai: false });
  await expect(page.getByText(/Es werden keine E-Mails versendet/)).toBeVisible();
});

test("Glocke mit Zähler, Lesen, Alle lesen, Löschen", async ({ page }) => {
  await mockApi(page, { authed: true });
  const m = await mockReportsApi(page);
  await page.goto("/");
  const bell = page.getByRole("link", { name: "Benachrichtigungen, 2 ungelesen" });
  await expect(bell).toBeVisible();
  await bell.click();
  await expect(page).toHaveURL(/\/benachrichtigungen$/);
  await expect(page.getByRole("heading", { name: "Benachrichtigungen", level: 1 })).toBeVisible();
  const list = page.getByRole("list", { name: "Benachrichtigungen" });
  await expect(list.getByRole("heading")).toHaveText(["Auffällige Entwicklung", "Bericht fertig", "Wartung"]);
  // neutral formuliert, ohne Alarm
  await expect(page.getByText(/rein statistische Beobachtung und keine medizinische Beurteilung/)).toBeVisible();
  await expect(page.getByText(/Alarm|Notfall|dringend/i)).toHaveCount(0);

  // Einzeln lesen
  await page.getByRole("button", { name: "Als gelesen markieren", exact: true }).first().click();
  await expect(page.getByRole("link", { name: "Benachrichtigungen, 1 ungelesen" })).toBeVisible();
  // «Öffnen» springt zum Bericht und markiert als gelesen
  await page.getByRole("button", { name: "Öffnen" }).last().click();
  await expect(page).toHaveURL(/\/berichte\/r1$/);
  await expect(page.getByRole("link", { name: "Benachrichtigungen", exact: true })).toBeVisible();
  expect(m.notifications.every((n) => n.read_at)).toBe(true);

  await page.goto("/benachrichtigungen");
  await page.getByRole("button", { name: "Ungelesen" }).click();
  await expect(page.getByText("Alles gelesen.")).toBeVisible();
  await page.getByRole("button", { name: "Alle", exact: true }).click();
  await page.getByRole("button", { name: "Benachrichtigung «Wartung» löschen" }).click();
  await expect(page.getByRole("heading", { name: "Wartung" })).toHaveCount(0);
  expect(m.notifications.map((n) => n.id)).toEqual(["n1", "n2"]);
});

test("«Alle als gelesen markieren» setzt den Zähler zurück", async ({ page }) => {
  await mockApi(page, { authed: true });
  await mockReportsApi(page);
  await page.goto("/benachrichtigungen");
  await expect(page.getByRole("link", { name: "Benachrichtigungen, 2 ungelesen" })).toBeVisible();
  await page.getByRole("button", { name: "Alle als gelesen markieren" }).click();
  await expect(page.getByRole("link", { name: "Benachrichtigungen", exact: true })).toBeVisible();
  await expect(page.getByTestId("unread-badge")).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Alle als gelesen markieren" })).toBeDisabled();
});

test("Einstellungen: Benachrichtigungsarten und Push-Hinweise", async ({ page }, testInfo) => {
  await mockApi(page, { authed: true });
  const m = await mockReportsApi(page);
  await page.goto("/einstellungen");
  await page.getByRole("button", { name: "Benachrichtigungen" }).click();
  await expect(page.getByRole("heading", { name: "Benachrichtigungsarten" })).toBeVisible();
  const trend = page.getByRole("group", { name: "Auffällige Entwicklung" });
  await expect(trend.getByRole("checkbox", { name: "In der App anzeigen" })).toBeChecked();
  await trend.getByRole("checkbox", { name: "In der App anzeigen" }).uncheck();
  await expect.poll(() => m.settings.find((s) => s.kind === "trend")).toEqual({ kind: "trend", enabled: false, push: true });
  await expect(trend.getByRole("checkbox", { name: "Push-Nachricht senden" })).toBeDisabled();
  await trend.getByRole("checkbox", { name: "In der App anzeigen" }).check();
  const goal = page.getByRole("group", { name: "Zwischenstand Ziel" });
  await goal.getByRole("checkbox", { name: "Push-Nachricht senden" }).uncheck();
  await expect.poll(() => m.settings.find((s) => s.kind === "goal_progress")).toEqual({ kind: "goal_progress", enabled: true, push: false });

  // Push: auf iOS-Geräten im Browser-Tab nur die Installationsanleitung, sonst Knopf nach Nutzeraktion
  if (testInfo.project.name === "iphone") {
    await expect(page.getByText("Auf iPhone und iPad nur als installierte App")).toBeVisible();
    await expect(page.getByRole("button", { name: "Push aktivieren" })).toHaveCount(0);
  } else {
    await expect(page.getByRole("button", { name: "Push aktivieren" })).toBeVisible();
    await expect(page.getByText(/Erlaubnis wird erst nach dem Klick/)).toBeVisible();
  }
  expect(m.calls.some((c) => c.path === "/push/subscribe")).toBe(false); // ohne Klick keine Anmeldung
});

test("Ziel anlegen und Fortschritt ansehen", async ({ page }) => {
  await mockApi(page, { authed: true });
  const m = await mockReportsApi(page);
  await page.goto("/ziele");
  await expect(page.getByText(/Noch keine Ziele/)).toBeVisible();
  await page.getByRole("button", { name: "Ziel hinzufügen" }).click();
  const dialog = page.getByRole("dialog", { name: "Ziel hinzufügen" });
  await expect(dialog).toBeVisible();
  await dialog.getByLabel("Kennzahl").selectOption({ label: "Schritte" });
  await dialog.getByLabel("Zielwert").fill("10000");
  await dialog.getByRole("button", { name: "Speichern" }).click();
  await expect(dialog).toBeHidden();
  const post = m.calls.find((c) => c.method === "POST" && c.path === "/goals");
  expect(post?.body).toMatchObject({ metric: "HKQuantityTypeIdentifierStepCount", period: "day", target: 10000, comparison: "gte", enabled: true });
  const bar = page.getByRole("progressbar", { name: "Schritte" });
  await expect(bar).toHaveAttribute("aria-valuenow", "60");
  await expect(page.getByText("Ziel: mindestens 10’000")).toBeVisible();
  await expect(page.getByRole("img", { name: "Verlauf des Ziels Schritte" })).toBeVisible();
});

test("Ziel-Widget im Dashboard", async ({ page }) => {
  await mockApi(page, { authed: true });
  await mockReportsApi(page, { widgetGoal: true, goals: [{ id: "g1", metric: "HKQuantityTypeIdentifierStepCount", period: "day", target: 10000, comparison: "gte", enabled: true, created_at: "2026-10-01T00:00:00Z", value: 7500 }] });
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "Ziel", level: 2 })).toBeVisible();
  const bar = page.getByRole("progressbar", { name: "Schritte" });
  await expect(bar).toHaveAttribute("aria-valuenow", "75");
  await expect(page.getByText("7’500")).toBeVisible();
  // «Widget hinzufügen» bietet die Art «Ziel» an
  await page.getByRole("button", { name: "Bearbeiten" }).click();
  await page.getByRole("button", { name: "Widget hinzufügen" }).click();
  await page.getByRole("button", { name: "Ziel", exact: true }).click();
  await expect(page.getByLabel("Ziel", { exact: true })).toBeVisible();
  await expect(page.getByRole("button", { name: "Hinzufügen", exact: true })).toBeDisabled();
  await page.getByLabel("Ziel", { exact: true }).selectOption({ index: 1 });
  await expect(page.getByRole("button", { name: "Hinzufügen", exact: true })).toBeEnabled();
});
