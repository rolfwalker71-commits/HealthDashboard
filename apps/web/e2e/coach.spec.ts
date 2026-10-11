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

const REPLY = "Deine Form ist **gut**, der Ruhepuls liegt bei 52 /min.\n[[viz:form]]\n\nBelastung ist ausgewogen. [[viz:load]] [[viz:evil]]";

/** Ersetzt die Browser-Sprachausgabe: merkt sich gesprochene Texte; `__finish()` beendet die laufende Ausgabe. */
async function fakeSpeech(page: import("@playwright/test").Page) {
  await page.addInitScript(() => {
    const w = window as unknown as Record<string, unknown>;
    w.__spoken = [] as string[];
    let queue: Array<{ text: string; onstart?: () => void; onend?: () => void }> = [];
    class U { text: string; lang = ""; rate = 1; volume = 1; voice = null; onstart: (() => void) | null = null; onend: (() => void) | null = null; onerror: (() => void) | null = null;
      constructor(t: string) { this.text = t; } }
    w.SpeechSynthesisUtterance = U;
    const synth = {
      getVoices: () => [{ lang: "de-CH", name: "Test", localService: true }],
      addEventListener() {}, removeEventListener() {},
      cancel() { queue = []; },
      speak(u: U) {
        if (u.volume === 0) return; // «Aufwecken» auf iOS
        (w.__spoken as string[]).push(u.text);
        queue.push(u as never);
        if (queue.length === 1) setTimeout(() => u.onstart?.(), 0);
      },
    };
    Object.defineProperty(window, "speechSynthesis", { value: synth, configurable: true });
    w.__finish = () => { const q = queue; queue = []; q.forEach((u) => u.onend?.()); };
  });
}

test("Coach: Erklärgrafiken aus Markern, unbekannte Marker erscheinen nicht", async ({ page }) => {
  await mockApi(page, { authed: true });
  await mockInsightsApi(page);
  await mockAi(page, { enabled: true, general: true, reply: REPLY });
  await page.goto("/");
  await page.getByRole("button", { name: "Coach öffnen" }).click();
  const panel = page.getByRole("dialog", { name: "Coach" });
  await panel.getByRole("button", { name: "Wie steht es heute um meine Form?" }).click();
  const form = panel.locator('figure[data-viz="form"]');
  await expect(form.getByRole("img", { name: /Tagesform: 72 \/ 100, besser als üblich/ })).toBeVisible();
  await expect(panel.locator('figure[data-viz="load"]').getByRole("img", { name: /Verhältnis: 1\.2, ausgewogen/ })).toBeVisible();
  await expect(panel.locator("figure")).toHaveCount(2);
  await expect(panel.getByText(/\[\[/)).toHaveCount(0);
});

test("Coach: Figur und Vorlesen (Browser-Stimme, ohne Marker und Markdown)", async ({ page }) => {
  await fakeSpeech(page);
  await mockApi(page, { authed: true });
  await mockInsightsApi(page);
  await mockAi(page, { enabled: true, general: true, reply: REPLY });
  await page.goto("/");
  await page.getByRole("button", { name: "Coach öffnen" }).click();
  const panel = page.getByRole("dialog", { name: "Coach" });
  await expect(panel.getByRole("img", { name: "Coach bereit" })).toBeVisible();
  await panel.getByLabel("Antworten automatisch vorlesen").check();
  await panel.getByRole("button", { name: "Wie steht es heute um meine Form?" }).click();
  await expect(panel.getByRole("img", { name: "Coach spricht" })).toBeVisible();
  const spoken = await page.evaluate(() => (window as unknown as { __spoken: string[] }).__spoken.join(" "));
  expect(spoken).toContain("Deine Form ist gut, der Ruhepuls liegt bei 52 pro Minute.");
  expect(spoken).not.toMatch(/\*|\[\[|viz/);
  await page.evaluate(() => (window as unknown as { __finish: () => void }).__finish());
  await expect(panel.getByRole("img", { name: "Coach bereit" })).toBeVisible();
  // einzelne Nachricht erneut vorlesen und mit Stopp abbrechen
  await panel.getByRole("button", { name: "Vorlesen" }).click();
  await expect(panel.getByRole("button", { name: "Stopp" }).first()).toBeVisible();
  await panel.getByRole("button", { name: "Stopp" }).first().click();
  await expect(panel.getByRole("img", { name: "Coach bereit" })).toBeVisible();
  // Einstellung bleibt im Browser erhalten
  await page.reload();
  await page.getByRole("button", { name: "Coach öffnen" }).click();
  await expect(page.getByRole("dialog", { name: "Coach" }).getByLabel("Antworten automatisch vorlesen")).toBeChecked();
});

/** Ersetzt <audio>-Wiedergabe: merkt sich abgespielte Quellen und beendet jede nach kurzer Zeit. */
async function fakeAudio(page: import("@playwright/test").Page) {
  await page.addInitScript(() => {
    const w = window as unknown as { __played: string[] };
    w.__played = [];
    class A {
      src = ""; onended: (() => void) | null = null; onerror: (() => void) | null = null;
      play() { w.__played.push(this.src); setTimeout(() => this.onended?.(), 20); return Promise.resolve(); }
      pause() {}
    }
    (window as unknown as { Audio: unknown }).Audio = A;
  });
}

test("Coach: Cloud-Stimme mit Zustimmung, Text geht an den Server, Wiedergabe über Audio", async ({ page }) => {
  await fakeAudio(page);
  await mockApi(page, { authed: true });
  await mockInsightsApi(page);
  const ai = await mockAi(page, { enabled: true, general: true, reply: "Alles **gut**. Mach weiter so.", cloudAvailable: true });
  await page.goto("/");
  await page.getByRole("button", { name: "Coach öffnen" }).click();
  const panel = page.getByRole("dialog", { name: "Coach" });
  const cloud = panel.getByRole("checkbox", { name: "Natürliche Stimme (Google Cloud)" });
  await expect(cloud).not.toBeChecked();
  await cloud.click(); // bleibt bis zur Zustimmung ausgeschaltet
  await expect(panel.getByText(/an Google Cloud gesendet/)).toBeVisible(); // erst nach Zustimmung eingeschaltet
  expect(ai.cloudVoice).toBeFalsy();
  await panel.getByRole("button", { name: "Zustimmen und einschalten" }).click();
  await expect(cloud).toBeChecked();
  expect(ai.cloudVoice).toBe(true);
  await panel.getByRole("button", { name: "Wie steht es heute um meine Form?" }).click();
  await panel.getByRole("button", { name: "Vorlesen" }).click();
  await expect.poll(() => ai.speechTexts!.length).toBeGreaterThan(0);
  expect(ai.speechTexts!.join(" ")).toBe("Alles gut. Mach weiter so.");
  await expect.poll(() => page.evaluate(() => (window as unknown as { __played: string[] }).__played.length)).toBeGreaterThan(0);
});

test("Coach: Limit der Cloud-Stimme führt zur Browser-Stimme", async ({ page }) => {
  await fakeSpeech(page);
  await fakeAudio(page);
  await mockApi(page, { authed: true });
  await mockInsightsApi(page);
  const ai = await mockAi(page, { enabled: true, general: true, reply: "Ruhepuls 52 /min.", cloudAvailable: true, speechStatus: 429 });
  ai.cloudVoice = true;
  await page.goto("/");
  await page.getByRole("button", { name: "Coach öffnen" }).click();
  const panel = page.getByRole("dialog", { name: "Coach" });
  await panel.getByRole("button", { name: "Wie steht es heute um meine Form?" }).click();
  await panel.getByRole("button", { name: "Vorlesen" }).click();
  await expect.poll(() => page.evaluate(() => (window as unknown as { __spoken: string[] }).__spoken.join(" "))).toContain("Ruhepuls 52 pro Minute.");
});
