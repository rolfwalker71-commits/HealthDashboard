import { expect, test } from "@playwright/test";
import { mockApi } from "./helpers";

test("Nachtansicht: Schlafphasen werden als Balken gezeichnet (nicht nur die Achsenbeschriftung)", async ({ page }) => {
  const errors: string[] = [];
  page.on("console", (m) => { if (m.type() === "error" || m.type() === "warning") errors.push(m.text()); });
  await mockApi(page, { authed: true });
  await page.goto("/gesundheit/schlaf/2026-10-09");
  const chart = page.getByRole("img", { name: "Schlafphasen" });
  await expect(chart).toBeVisible();
  await expect.poll(async () => chart.locator("canvas").count()).toBeGreaterThan(0);
  // Kernschlaf (#6366f1) und Tiefschlaf (#4338ca) müssen als Pixel vorkommen
  await expect.poll(async () => page.evaluate(() => {
    const c = document.querySelector('[aria-label="Schlafphasen"] canvas') as HTMLCanvasElement | null;
    if (!c) return 0;
    const d = c.getContext("2d")!.getImageData(0, 0, c.width, c.height).data;
    let n = 0;
    for (let i = 0; i < d.length; i += 4) {
      const [r, g, b] = [d[i], d[i + 1], d[i + 2]];
      if ((Math.abs(r - 99) < 6 && Math.abs(g - 102) < 6 && Math.abs(b - 241) < 6) || (Math.abs(r - 67) < 6 && Math.abs(g - 56) < 6 && Math.abs(b - 202) < 6)) n++;
    }
    return n;
  })).toBeGreaterThan(500);
  expect(errors.filter((e) => /not exists|forget to import/i.test(e))).toEqual([]);
});
