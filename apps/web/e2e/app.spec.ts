import { expect, test } from "@playwright/test";
import { login, mockApi } from "./helpers";

test("Anmeldung, Dashboard mit Widgets, Abmeldung", async ({ page }) => {
  await mockApi(page);
  await login(page);
  await expect(page.getByRole("heading", { name: "Dashboard" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Schritte" })).toBeVisible();
  await expect(page.getByText("78.4 kg")).toBeVisible();
  await expect(page.getByText("01.10.2026 07:30")).toBeVisible(); // 05:30 UTC = 07:30 Sommerzeit, Format dd.MM.yyyy HH:mm
  await page.goto("/einstellungen");
  await page.getByRole("button", { name: "Abmelden" }).click();
  await expect(page).toHaveURL(/\/login$/);
});

test("geschützte Seiten leiten ohne Sitzung auf die Anmeldung", async ({ page }) => {
  await mockApi(page);
  await page.goto("/gesundheit");
  await expect(page).toHaveURL(/\/login$/);
});

test("Gesundheitsdaten: Liste mit Verläufen, Fly-in und Detailseite", async ({ page }) => {
  await mockApi(page, { authed: true });
  await page.goto("/gesundheit");
  await expect(page.getByRole("heading", { name: "Aktivität" })).toBeVisible();
  await expect(page.getByRole("img", { name: "Verlauf Schritte" })).toBeVisible(); // Verlauf ohne Aufklappen
  await page.getByRole("button", { name: "Schritte im Detail öffnen" }).click();
  const panel = page.getByRole("dialog", { name: "Schritte" });
  await expect(panel.getByRole("img", { name: /Diagramm/ })).toBeVisible();
  await expect(panel.getByRole("heading", { name: "Was bedeutet das?" })).toBeVisible();
  // Beim Schliessen fährt das Panel hinaus (gleiche Bewegung wie beim Öffnen), statt sofort zu verschwinden
  await page.evaluate(() => {
    (window as unknown as { sawExit: boolean }).sawExit = false;
    new MutationObserver(() => { if (document.querySelector(".side-panel-out")) (window as unknown as { sawExit: boolean }).sawExit = true; })
      .observe(document.body, { subtree: true, childList: true, attributes: true, attributeFilter: ["class"] });
  });
  await page.keyboard.press("Escape");
  await expect(panel).toHaveCount(0);
  expect(await page.evaluate(() => (window as unknown as { sawExit: boolean }).sawExit)).toBe(true);
  await page.getByRole("button", { name: "Schritte im Detail öffnen" }).click();
  await page.getByRole("dialog", { name: "Schritte" }).getByRole("link", { name: /Vollständige Seite/ }).click();
  await expect(page).toHaveURL(/\/gesundheit\/HKQuantityTypeIdentifierStepCount$/);
  await expect(page.locator('[role="dialog"]')).toHaveCount(0); // Fly-in ist ganz ausgefahren (beim Hinausfahren ist er für Hilfsmittel schon verborgen)
  await expect(page.getByRole("heading", { name: "Schritte" })).toBeVisible();
  await expect(page.getByText(/Tage ohne Messung bleiben leer/)).toBeVisible();
  await expect(page.getByRole("img", { name: /Diagramm/ })).toBeVisible();
});

test("Dashboard bearbeiten: Widget entfernen und speichern", async ({ page }) => {
  await mockApi(page, { authed: true });
  const calls: string[] = [];
  await page.route("**/api/v1/dashboards/d1", (r) => { calls.push(`${r.request().method()} /dashboards/d1`); return r.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ id: "d1", name: "Übersicht", position: 0, widgets: [] }) }); });
  await page.goto("/");
  await page.getByRole("button", { name: "Bearbeiten" }).click();
  await page.getByRole("button", { name: "Entfernen" }).first().click();
  await page.getByRole("button", { name: "Fertig" }).click();
  await expect.poll(() => calls.some((c) => c === "PUT /dashboards/d1")).toBe(true);
});

test("PWA: Manifest, Icons und Service Worker; API wird nie gecacht", async ({ page, request }) => {
  await mockApi(page, { authed: true });
  await page.goto("/");
  const manifest = await (await request.get("/manifest.webmanifest")).json();
  expect(manifest).toMatchObject({ display: "standalone", start_url: "/", lang: "de-CH" });
  expect(manifest.icons.map((i: { sizes: string }) => i.sizes)).toEqual(expect.arrayContaining(["192x192", "512x512"]));
  for (const i of manifest.icons) expect((await request.get(`/${i.src}`)).ok()).toBe(true);
  expect((await request.get("/apple-touch-icon.png")).ok()).toBe(true);
  const sw = await (await request.get("/sw.js")).text();
  expect(sw).toContain("denylist:[/^\\/api\\//]");
  expect(sw).not.toMatch(/runtimeCaching|StaleWhileRevalidate|NetworkFirst|CacheFirst/);
  await expect.poll(async () => page.evaluate(async () => (await navigator.serviceWorker.getRegistration())?.scope ?? null)).toContain("localhost:4173");
  // Es dürfen keine Cache-Einträge für /api existieren.
  const apiCached = await page.evaluate(async () => {
    for (const name of await caches.keys()) for (const req of await (await caches.open(name)).keys()) if (new URL(req.url).pathname.startsWith("/api/")) return true;
    return false;
  });
  expect(apiCached).toBe(false);
});

test("Offline-Hinweis erscheint ohne Verbindung", async ({ page, context }) => {
  await mockApi(page, { authed: true });
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "Dashboard" })).toBeVisible();
  await context.setOffline(true);
  await expect(page.getByRole("status").filter({ hasText: "Keine Verbindung" })).toBeVisible();
  await context.setOffline(false);
  await expect(page.getByText("Keine Verbindung. Neue Auswertungen")).toBeHidden();
});

test("Dunkelmodus und Sprache umschaltbar", async ({ page }) => {
  await mockApi(page, { authed: true });
  await page.goto("/einstellungen");
  await page.getByRole("button", { name: "Dunkel" }).click();
  await expect(page.locator("html")).toHaveClass(/dark/);
  await page.getByLabel("Sprache").selectOption("en");
  await expect(page.getByRole("heading", { name: "Settings" })).toBeVisible();
});

test("Abmeldung entfernt lokale Offline-Daten", async ({ page }) => {
  await mockApi(page, { authed: true });
  await page.goto("/einstellungen");
  await page.getByRole("button", { name: "Datenschutz" }).click();
  await page.getByLabel("Dashboard-Daten offline verfügbar halten").check();
  expect(await page.evaluate(() => localStorage.getItem("hd.offline.enabled"))).toBe("1");
  await page.getByRole("button", { name: "Abmelden" }).click();
  await expect(page).toHaveURL(/\/login$/);
  expect(await page.evaluate(() => Object.keys(localStorage).filter((k) => k.startsWith("hd.offline")))).toEqual([]);
});

test("Navigation: Smartphone zeigt Tab-Leiste, Desktop Seitenleiste", async ({ page }, info) => {
  await mockApi(page, { authed: true });
  await page.goto("/");
  const nav = page.getByRole("navigation", { name: "Hauptnavigation" });
  if (info.project.name === "iphone") {
    await expect(nav.last().getByRole("link", { name: "Mehr" })).toBeVisible();
    await nav.last().getByRole("link", { name: "Mehr" }).click();
    for (const l of ["KI-Assistent", "Berichte", "Einstellungen"]) await expect(page.getByRole("link", { name: l })).toBeVisible();
  } else {
    for (const l of ["Dashboard", "Gesundheit", "Aktivitäten", "Analysen", "KI-Assistent", "Berichte", "Einstellungen"]) await expect(nav.first().getByRole("link", { name: l })).toBeVisible();
  }
});
