import { expect, test } from "@playwright/test";
import { mockApi } from "./helpers";

const MAPKIT_STUB = `
window.__mk = { overlays: 0, annotations: 0, inits: 0, token: null };
window.mapkit = {
  init(o) { window.__mk.inits++; o.authorizationCallback((t) => { window.__mk.token = t; }); },
  addEventListener() {},
  FeatureVisibility: { Hidden: 0 },
  Coordinate: class { constructor(a, b) { this.latitude = a; this.longitude = b; } },
  Padding: class {}, Style: class { constructor(o) { this.o = o; } },
  PolylineOverlay: class { constructor(p, o) { this.points = p; } },
  MarkerAnnotation: class { constructor(c, o) { this.c = c; } },
  Map: class {
    constructor(el, o) { el.setAttribute("data-mapkit-ready", "1"); window.__mk.options = o; }
    addOverlay(o) { window.__mk.overlays++; window.__mk.points = o.points.length; }
    addAnnotation() { window.__mk.annotations++; } removeAnnotation() {} showItems() {} destroy() {}
  },
};
window.mapkit.Map.ColorSchemes = { Dark: "dark", Light: "light" };
`;

async function withProvider(page: import("@playwright/test").Page, provider: "apple" | "osm") {
  await mockApi(page, { authed: true });
  await page.route("**/api/v1/config", (r) => r.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ map: { provider, tiles: [], attribution: "" } }) }));
  await page.route("**/api/v1/config/mapkit-token", (r) => r.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ token: "TESTTOKEN", expires_in: 1800 }) }));
}

test("Apple Karten: MapKit JS wird geladen, mit Server-Token initialisiert und zeichnet Route, Start und Ziel", async ({ page }) => {
  await withProvider(page, "apple");
  await page.route("https://cdn.apple-mapkit.com/**", (r) => r.fulfill({ status: 200, contentType: "text/javascript", body: MAPKIT_STUB }));
  await page.goto("/aktivitaeten/w1");
  await expect(page.locator('[data-map="apple"][data-mapkit-ready="1"]')).toBeVisible();
  const mk = await page.evaluate(() => (window as unknown as { __mk: Record<string, unknown> }).__mk);
  expect(mk.inits).toBe(1);
  expect(mk.token).toBe("TESTTOKEN");
  expect(mk.overlays).toBe(1);
  expect(mk.points).toBe(4);
  expect(mk.annotations).toBe(2);
});

test("Apple Karten nicht erreichbar: automatischer Rückfall auf die MapLibre-Karte", async ({ page }) => {
  await withProvider(page, "apple");
  await page.route("https://cdn.apple-mapkit.com/**", (r) => r.abort());
  await page.goto("/aktivitaeten/w1");
  await expect(page.locator('[data-map="apple"]')).toHaveCount(0);
  await expect(page.getByRole("region", { name: "Karte der Strecke" }).or(page.getByText("Die Karte kann auf diesem Gerät nicht angezeigt werden."))).toBeVisible();
});

test("Ohne Apple-Einrichtung wird kein Apple-Skript geladen (Datenschutz)", async ({ page }) => {
  await withProvider(page, "osm");
  let appleRequests = 0;
  await page.route("https://cdn.apple-mapkit.com/**", (r) => { appleRequests++; return r.abort(); });
  await page.goto("/aktivitaeten/w1");
  await expect(page.getByRole("heading", { name: "Strecke" })).toBeVisible();
  await page.waitForTimeout(500);
  expect(appleRequests).toBe(0);
});
