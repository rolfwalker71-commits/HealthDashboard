import { expect, test } from "@playwright/test";
import { mockApi } from "./helpers";

const CATS = [{ id: "activity", sensitive: false }, { id: "heart", sensitive: false }, { id: "symptoms", sensitive: true }, { id: "workout", sensitive: false }, { id: "gps", sensitive: true }];

async function sharingMocks(page: import("@playwright/test").Page, opts: { withMe?: boolean } = {}) {
  const puts: unknown[] = [];
  const seenOwner: string[] = [];
  await page.route("**/api/v1/sharing/**", async (r) => {
    const p = new URL(r.request().url()).pathname.replace("/api/v1", "");
    const ok = (b: unknown) => r.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(b) });
    if (p === "/sharing/categories") return ok(CATS);
    if (p === "/sharing/family-members") return ok([{ id: "p2", display_name: "Anna" }]);
    if (p === "/sharing/grants" && r.request().method() === "GET") return ok([]);
    if (p === "/sharing/grants/p2" && r.request().method() === "PUT") { puts.push(r.request().postDataJSON()); return ok({}); }
    if (p === "/sharing/shared-with-me") return ok(opts.withMe ? [{ owner: { id: "p2", display_name: "Anna" }, categories: ["activity", "gps"] }] : []);
    return ok({});
  });
  await page.route("**/api/v1/data/types*", async (r) => { seenOwner.push(new URL(r.request().url()).searchParams.get("owner") ?? ""); return r.fallback(); });
  return { puts, seenOwner };
}

test("Freigaben: Kategorien wählen, GPS-Warnung, speichern", async ({ page }) => {
  await mockApi(page, { authed: true });
  const { puts } = await sharingMocks(page);
  await page.goto("/einstellungen");
  await page.getByRole("button", { name: "Freigaben" }).click();
  await expect(page.getByText("Standardmässig sind alle deine Gesundheitsdaten privat")).toBeVisible();
  await expect(page.getByText("Nichts freigegeben")).toBeVisible();
  await page.getByLabel(/Aktivität/).check();
  await page.getByLabel(/GPS-Routen/).check();
  await expect(page.getByRole("note")).toContainText("GPS-Routen zeigen, wo du dich aufhältst");
  await page.getByRole("button", { name: "Freigaben speichern" }).click();
  await expect.poll(() => puts.length).toBe(1);
  expect(puts[0]).toEqual({ categories: expect.arrayContaining(["activity", "gps"]) });
});

test("Fremdansicht: Auswahl «Daten von», Hinweisband, owner-Parameter, Rückkehr zu eigenen Daten", async ({ page }) => {
  await mockApi(page, { authed: true });
  const { seenOwner } = await sharingMocks(page, { withMe: true });
  await page.goto("/gesundheit");
  const select = page.getByLabel("Daten von");
  await expect(select).toBeVisible();
  await select.selectOption({ label: "Anna" });
  await expect(page.getByRole("status").filter({ hasText: "Du siehst die freigegebenen Daten von Anna" })).toContainText("GPS-Routen");
  await expect.poll(() => seenOwner.includes("p2")).toBe(true);
  await select.selectOption({ label: "Meine Daten" });
  await expect(page.getByText("Du siehst die freigegebenen Daten")).toBeHidden();
});

test("Ohne Freigaben erscheint die Auswahl «Daten von» nicht", async ({ page }) => {
  await mockApi(page, { authed: true });
  await sharingMocks(page);
  await page.goto("/gesundheit");
  await expect(page.getByRole("heading", { name: "Gesundheit" })).toBeVisible();
  await expect(page.getByLabel("Daten von")).toHaveCount(0);
});
