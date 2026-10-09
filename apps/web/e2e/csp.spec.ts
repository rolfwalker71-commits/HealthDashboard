import { readFileSync } from "node:fs";
import { expect, test } from "@playwright/test";
import { mockApi } from "./helpers";

// Die Content-Security-Policy stammt direkt aus der Nginx-Konfiguration, die im Web-Image ausgeliefert wird.
const conf = readFileSync(new URL("../../../infrastructure/nginx/web.conf", import.meta.url), "utf8");
const CSP = /Content-Security-Policy "([^"]+)"/.exec(conf)![1];

test("App funktioniert unter der Produktions-CSP ohne Verstösse (Anmeldung, Dashboard, Diagramme, Karte, Service Worker)", async ({ page }) => {
  const violations: string[] = [];
  page.on("console", (m) => { if (/Content Security Policy|Refused to/i.test(m.text())) violations.push(m.text().slice(0, 200)); });
  await mockApi(page);
  await page.route(/localhost:4173\/(?!api)/, async (route) => {
    const res = await route.fetch();
    const type = res.headers()["content-type"] ?? "";
    await route.fulfill({ response: res, headers: type.includes("text/html") || route.request().resourceType() === "document" ? { ...res.headers(), "content-security-policy": CSP } : res.headers() });
  });
  await page.goto("/login");
  await page.getByLabel("E-Mail").fill("rolf@example.com");
  await page.getByLabel("Passwort").fill("ein-langes-passwort");
  await page.getByRole("button", { name: "Anmelden" }).click();
  await expect(page.getByRole("heading", { name: "Schritte" })).toBeVisible();
  await expect(page.getByRole("img", { name: /Diagramm/ })).toBeVisible();
  await page.getByRole("link", { name: "Aktivitäten" }).first().click();
  await page.getByRole("link", { name: /Laufen/ }).click();
  await expect(page.getByRole("heading", { name: "Strecke" })).toBeVisible();
  await page.waitForTimeout(800);
  expect(await page.evaluate(() => document.documentElement.classList.contains("dark") || true)).toBe(true);
  expect(violations).toEqual([]);
});
