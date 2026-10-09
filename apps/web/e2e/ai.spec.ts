import { expect, test } from "@playwright/test";
import { mockApi } from "./helpers";
import { mockAi } from "./mocks-ai";

test("KI nicht aktiviert: verständlicher Hinweis, übrige Seiten funktionieren", async ({ page }) => {
  await mockApi(page, { authed: true });
  await mockAi(page, { enabled: false });
  await page.goto("/assistent");
  await expect(page.getByRole("heading", { name: "KI-Assistent" })).toBeVisible();
  await expect(page.getByText("Der KI-Assistent ist nicht aktiviert")).toBeVisible();
  await expect(page.getByText(/standardmässig ausgeschaltet/)).toBeVisible();
  await expect(page.getByRole("textbox")).toHaveCount(0);
  await page.goto("/analysen");
  await expect(page.getByRole("heading", { name: "Analysen" })).toBeVisible();
});

test("Zustimmung, Frage stellen, Antwort mit Werkzeug-Hinweisen, Widerruf", async ({ page }) => {
  await mockApi(page, { authed: true });
  const ai = await mockAi(page);
  await page.goto("/assistent");

  // Zustimmungsdialog
  await expect(page.getByRole("heading", { name: "KI-Assistent aktivieren?" })).toBeVisible();
  await expect(page.getByText(/Klinische Daten \(Health Records\) werden nie übertragen/)).toBeVisible();
  await expect(page.getByText(/OpenAI \(externer Dienst\)/)).toBeVisible();
  const accept = page.getByRole("button", { name: "Zustimmen und starten" });
  await expect(accept).toBeDisabled();
  await page.getByLabel(/Ich habe das gelesen/).check();
  await expect(page.getByLabel(/Auch sensible Daten erlauben/)).not.toBeChecked();
  await accept.click();

  // Chat mit Beispielfragen
  const input = page.getByRole("textbox", { name: "Deine Frage an den Assistenten" });
  await expect(input).toBeVisible();
  await expect(page.getByText(/Keine Diagnose\./)).toBeVisible();
  expect(ai.bodies["POST /ai/consent"]).toEqual({ general: true, sensitive: false });
  for (const q of ["Gewicht", "Schlaf", "Ruhepuls", "Rad gefahren", "HRV", "fit war ich"]) {
    await expect(page.getByRole("button", { name: new RegExp(q) }).first()).toBeVisible();
  }
  await page.getByRole("button", { name: /Rad gefahren/ }).click();

  const log = page.getByRole("log", { name: "Konversation" });
  await expect(log.getByText("1’250 km")).toBeVisible();
  await expect(log.getByText("09.10.2026 10:00").first()).toBeVisible();
  await page.getByText("Verwendete Daten und Abfragen (2)").click();
  await expect(log.getByText("Trainingssummen berechnet")).toBeVisible();
  await expect(log.getByText("01.01.2026 – 09.10.2026")).toBeVisible();
  await expect(log.getByText("nicht freigegeben")).toBeVisible();
  expect(ai.bodies["POST /ai/conversations/c1/messages"]).toMatchObject({ model_id: "m1", lang: "de" });
  const toggle = page.getByRole("button", { name: /^Konversationen \(/ }); // mobil: Liste hinter Schalter
  if (await toggle.isVisible()) await toggle.click();
  await expect(page.getByRole("button", { name: /Konversation «.*» löschen/ })).toBeVisible();

  // Widerruf in den Einstellungen
  page.on("dialog", (d) => void d.accept());
  await page.goto("/einstellungen");
  await page.getByRole("button", { name: "KI", exact: true }).click();
  await expect(page.getByTestId("ai-state")).toHaveText("Aktiv");
  await page.getByRole("button", { name: "Zustimmung widerrufen" }).click();
  await expect(page.getByTestId("ai-state")).toHaveText("Verfügbar, Zustimmung fehlt");
  await page.goto("/assistent");
  await expect(page.getByRole("heading", { name: "KI-Assistent aktivieren?" })).toBeVisible();
});

test("sensible Daten sind eine getrennte Zustimmung", async ({ page }) => {
  await mockApi(page, { authed: true });
  const ai = await mockAi(page);
  await page.goto("/assistent");
  await page.getByLabel(/Ich habe das gelesen/).check();
  await page.getByLabel(/Auch sensible Daten erlauben/).check();
  await page.getByRole("button", { name: "Zustimmen und starten" }).click();
  await expect(page.getByRole("textbox", { name: "Deine Frage an den Assistenten" })).toBeVisible();
  expect(ai.bodies["POST /ai/consent"]).toEqual({ general: true, sensitive: true });
  await page.goto("/einstellungen");
  await page.getByRole("button", { name: "KI", exact: true }).click();
  await expect(page.getByLabel(/Auch sensible Daten erlauben/)).toBeChecked();
});

test("Fehler vom Anbieter werden verständlich angezeigt, die Frage bleibt erhalten", async ({ page }) => {
  await mockApi(page, { authed: true });
  await mockAi(page, { general: true, failChat: true });
  await page.goto("/assistent");
  const input = page.getByRole("textbox", { name: "Deine Frage an den Assistenten" });
  await input.fill("Wie war mein Schlaf?");
  await page.getByRole("button", { name: "Senden" }).click();
  await expect(page.getByRole("alert")).toContainText("nicht erreichbar");
  await expect(input).toHaveValue("Wie war mein Schlaf?");
});

test("Administration: Anbieter, Modelle, Preise, Test und Nutzung", async ({ page }) => {
  await mockApi(page, { authed: true });
  const ai = await mockAi(page);
  await page.goto("/einstellungen");
  await page.getByRole("button", { name: "Administration" }).click();
  const section = page.getByRole("region", { name: /KI \(Anbieter, Modelle, Nutzung\)/ });
  await expect(section.getByText(/Schlüssel gesetzt \(…1234\)/)).toBeVisible();
  await expect(section.getByText(/Gesundheitsdaten und Konversationsinhalte anderer Personen sind für dich nicht einsehbar/)).toBeVisible();
  await section.getByRole("button", { name: /Verbindung testen/ }).click();
  await expect(section.getByText("Verbindung funktioniert. Der Anbieter meldet 14 Modelle.")).toBeVisible();
  await expect(section.getByLabel(/Preis Eingabe je 1 Mio\. Tokens/)).toHaveValue("3");

  // Anbieter anlegen
  await section.getByLabel("Bezeichnung").fill("Lokales Ollama");
  await section.getByLabel("Art").selectOption("ollama");
  await section.getByLabel("Adresse (optional)").fill("http://ollama:11434");
  await section.getByRole("button", { name: "Anbieter hinzufügen" }).last().click();
  await expect(section.getByRole("button", { name: "Löschen (Lokales Ollama)" })).toBeVisible();
  expect(ai.bodies["POST /admin/ai/providers"]).toMatchObject({ kind: "ollama", name: "Lokales Ollama", base_url: "http://ollama:11434", api_key: null });

  // Nutzung
  const table = section.getByRole("table", { name: "Nutzung" });
  await expect(table.getByText("08.10.2026")).toBeVisible();
  await expect(table.getByText("1’234’567").first()).toBeVisible();
  await section.getByRole("button", { name: "Benutzer" }).click();
  await expect(table.getByText("Rolf")).toBeVisible();
});
