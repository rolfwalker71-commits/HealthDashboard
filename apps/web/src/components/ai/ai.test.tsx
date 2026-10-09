import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import "../../i18n";
import i18n from "../../i18n";
import { AdminAiPanel } from "../../pages/AdminAiPanel";
import { AssistantPage } from "../../pages/AssistantPage";
import type { AiStatus } from "./api";
import { AiSettingsTab } from "./AiSettingsTab";
import { assistantState, canGrant, parseBlocks, parseInline, parsePrice, providerKinds, toolStatusKey, traceArgs } from "./logic";

vi.mock("../../lib/auth", () => ({
  useAuth: () => ({ user: { id: "u1", email: "a@example.com", display_name: "A", role: "admin", locale: "de-CH", timezone: "Europe/Zurich" } }),
}));

const MODEL = { id: "m1", name: "Test-Modell", provider_kind: "openai" as const };
const status = (over: Partial<AiStatus> = {}, consent: Partial<AiStatus["consent"]> = {}): AiStatus => ({
  enabled: true, models: [MODEL], default_model_id: "m1",
  consent: { general: false, sensitive: false, version: null, text_version: "1", ...consent }, ...over,
});

type Call = { method: string; path: string; body: unknown };
function mockFetch(handler: (c: Call) => unknown | Response) {
  const calls: Call[] = [];
  vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
    const call = { method: init?.method ?? "GET", path: String(url).replace("/api/v1", ""), body: init?.body ? JSON.parse(init.body as string) : undefined };
    calls.push(call);
    const r = handler(call);
    if (r instanceof Response) return r;
    return new Response(r === undefined ? "{}" : JSON.stringify(r), { status: 200, headers: { "Content-Type": "application/json" } });
  }));
  return calls;
}
const err = (status: number, detail: string) => new Response(JSON.stringify({ detail }), { status, headers: { "Content-Type": "application/json" } });
function renderUi(ui: React.ReactElement) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(<QueryClientProvider client={qc}><MemoryRouter>{ui}</MemoryRouter></QueryClientProvider>);
}
beforeAll(() => i18n.changeLanguage("de"));
afterEach(() => vi.unstubAllGlobals());

describe("Logik", () => {
  it("bestimmt den Zustand des Assistenten", () => {
    expect(assistantState(undefined)).toBe("loading");
    expect(assistantState(status({ enabled: false, models: [] }))).toBe("disabled");
    expect(assistantState(status({ models: [] }))).toBe("disabled");
    expect(assistantState(status())).toBe("needs_consent");
    expect(assistantState(status({}, { general: true }))).toBe("ready");
  });
  it("sammelt die Anbieterarten ohne Duplikate", () => {
    const s = status({ models: [MODEL, { ...MODEL, id: "m2" }, { id: "m3", name: "L", provider_kind: "ollama" }] });
    expect(providerKinds(s)).toEqual(["openai", "ollama"]);
  });
  it("verlangt das Lesen der Erklärung für die Zustimmung", () => {
    expect(canGrant({ understood: false, sensitive: true })).toBe(false);
    expect(canGrant({ understood: true, sensitive: false })).toBe(true);
  });
  it("zerlegt Antworten in Absätze, Listen und fetten Text ohne HTML", () => {
    expect(parseBlocks("Hallo **Welt**\nzweite Zeile\n\n- a\n- b\n\n1. x\n2. y")).toEqual([
      { kind: "p", text: "Hallo **Welt**\nzweite Zeile" }, { kind: "ul", items: ["a", "b"] }, { kind: "ol", items: ["x", "y"] }]);
    expect(parseInline("a **b** c")).toEqual([{ bold: false, text: "a " }, { bold: true, text: "b" }, { bold: false, text: " c" }]);
    expect(parseInline("<img src=x onerror=alert(1)>")).toEqual([{ bold: false, text: "<img src=x onerror=alert(1)>" }]);
  });
  it("liest Preise in Schweizer und englischer Schreibweise", () => {
    expect(parsePrice("")).toBeNull();
    expect(parsePrice("2,5")).toBe(2.5);
    expect(parsePrice("1’200.5")).toBe(1200.5);
    expect(Number.isNaN(parsePrice("-1"))).toBe(true);
    expect(Number.isNaN(parsePrice("abc"))).toBe(true);
  });
  it("beschreibt Werkzeugaufrufe ohne Werte", () => {
    const call = { name: "get_series", arguments: { type: "Steps", from: "2026-03-01", to: "2026-03-31" }, ok: true };
    expect(traceArgs(call, (id) => `N:${id}`, (d) => d.split("-").reverse().join("."))).toEqual(["N:Steps", "01.03.2026 – 31.03.2026"]);
    expect(toolStatusKey(call)).toBe("ok");
    expect(toolStatusKey({ ...call, ok: false, code: "not_released" })).toBe("notReleased");
    expect(toolStatusKey({ ...call, ok: false, code: "x" })).toBe("failed");
  });
});

describe("Assistent", () => {
  it("erklärt, dass die KI nicht aktiviert ist", async () => {
    mockFetch(() => status({ enabled: false, models: [] }));
    renderUi(<AssistantPage />);
    expect(await screen.findByText("Der KI-Assistent ist nicht aktiviert")).toBeInTheDocument();
    expect(screen.queryByRole("textbox")).toBeNull();
  });

  it("verlangt die Zustimmung und sendet sie getrennt für sensible Daten", async () => {
    let s = status();
    const calls = mockFetch((c) => {
      if (c.path === "/ai/status") return s;
      if (c.path === "/ai/consent") { s = status({}, { general: true, sensitive: (c.body as { sensitive: boolean }).sensitive }); return s.consent; }
      if (c.path === "/ai/conversations") return [];
      return {};
    });
    renderUi(<AssistantPage />);
    const accept = await screen.findByRole("button", { name: "Zustimmen und starten" });
    expect(accept).toBeDisabled();
    expect(screen.getByText(/keine Diagnosen/)).toBeInTheDocument();
    expect(screen.getByText(/OpenAI \(externer Dienst\)/)).toBeInTheDocument();
    expect(screen.getByLabelText(/Auch sensible Daten erlauben/)).not.toBeChecked();
    await userEvent.click(screen.getByLabelText(/Ich habe das gelesen/));
    expect(accept).toBeEnabled();
    await userEvent.click(accept);
    await screen.findByRole("textbox", { name: "Deine Frage an den Assistenten" });
    expect(calls.find((c) => c.path === "/ai/consent")?.body).toEqual({ general: true, sensitive: false });
  });

  it("stellt eine Frage und zeigt Antwort samt aufklappbarer Werkzeug-Hinweise", async () => {
    let conv: unknown[] = [];
    const detail = {
      id: "c1", title: "Wie viele Schritte?", model_id: "m1", created_at: "2026-10-09T08:00:00Z", updated_at: "2026-10-09T08:00:05Z",
      messages: [] as unknown[],
    };
    const reply = {
      user_message: { id: "a", role: "user", content: "Wie viele Schritte?", tool_calls: null, created_at: "2026-10-09T08:00:00Z" },
      assistant_message: { id: "b", role: "assistant", content: "Du bist **8’000** Schritte gelaufen.", created_at: "2026-10-09T08:00:05Z",
        tool_calls: [{ name: "get_series", arguments: { type: "HKQuantityTypeIdentifierStepCount", from: "2026-10-01", to: "2026-10-08" }, ok: true }] },
      conversation: { ...detail, messages: undefined },
    };
    const calls = mockFetch((c) => {
      if (c.path === "/ai/status") return status({}, { general: true });
      if (c.path === "/sync/catalog") return { version: 1, types: [{ id: "HKQuantityTypeIdentifierStepCount", kind: "quantity", group: "activity", unit: "count", aggregation: "sum", sync: "sync", sensitive: false, name: { de: "Schritte", en: "Steps" } }] };
      if (c.path === "/ai/conversations" && c.method === "POST") return { ...detail, messages: undefined };
      if (c.path === "/ai/conversations") return conv;
      if (c.path === "/ai/conversations/c1/messages") { detail.messages = [reply.user_message, reply.assistant_message]; conv = [{ ...detail }]; return reply; }
      if (c.path === "/ai/conversations/c1") return detail;
      return {};
    });
    renderUi(<AssistantPage />);
    expect(await screen.findByText(/Keine Diagnose\./)).toBeInTheDocument();
    await userEvent.click(await screen.findByRole("button", { name: "Wie viele Kilometer bin ich dieses Jahr Rad gefahren?" }));
    const log = await screen.findByRole("log", { name: "Konversation" });
    await within(log).findByText("8’000");
    const send = calls.find((c) => c.path === "/ai/conversations/c1/messages")!;
    expect(send.body).toMatchObject({ content: "Wie viele Kilometer bin ich dieses Jahr Rad gefahren?", model_id: "m1", lang: "de" });
    const summary = await screen.findByText("Verwendete Daten und Abfragen (1)");
    await userEvent.click(summary);
    expect(await screen.findByText("Zeitreihe abgerufen")).toBeVisible();
    expect(screen.getByText(/Schritte/, { selector: "span.muted" })).toBeInTheDocument();
    expect(screen.getByText(/01\.10\.2026 – 08\.10\.2026/)).toBeInTheDocument();
  });

  it("zeigt Fehler verständlich an und behält die Frage", async () => {
    mockFetch((c) => {
      if (c.path === "/ai/status") return status({}, { general: true });
      if (c.path === "/ai/conversations" && c.method === "POST") return { id: "c1", title: "", model_id: "m1", created_at: "", updated_at: "" };
      if (c.path === "/ai/conversations/c1/messages") return err(502, "Der KI-Anbieter ist nicht erreichbar. Bitte Adresse und Netzwerk prüfen.");
      if (c.path === "/ai/conversations") return [];
      return {};
    });
    renderUi(<AssistantPage />);
    const box = await screen.findByRole("textbox", { name: "Deine Frage an den Assistenten" });
    await userEvent.type(box, "Hallo?");
    await userEvent.click(screen.getByRole("button", { name: "Senden" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("nicht erreichbar");
    await waitFor(() => expect(box).toHaveValue("Hallo?"));
  });

  it("wechselt zur Zustimmung, wenn der Server 403 meldet (Widerruf in anderem Tab)", async () => {
    let revoked = false;
    mockFetch((c) => {
      if (c.path === "/ai/status") return status({}, { general: !revoked });
      if (c.path === "/ai/conversations" && c.method === "POST") { revoked = true; return err(403, "Für den KI-Assistenten fehlt deine Zustimmung."); }
      if (c.path === "/ai/conversations") return [];
      return {};
    });
    renderUi(<AssistantPage />);
    await userEvent.type(await screen.findByRole("textbox", { name: "Deine Frage an den Assistenten" }), "Hi");
    await userEvent.click(screen.getByRole("button", { name: "Senden" }));
    expect(await screen.findByRole("button", { name: "Zustimmen und starten" })).toBeInTheDocument();
  });
});

describe("Einstellungen → KI", () => {
  it("widerruft die Zustimmung nach Bestätigung", async () => {
    let s = status({}, { general: true, sensitive: true });
    const calls = mockFetch((c) => {
      if (c.path === "/ai/status") return s;
      if (c.path === "/ai/consent" && c.method === "DELETE") { s = status(); return s.consent; }
      return {};
    });
    vi.spyOn(window, "confirm").mockReturnValue(true);
    renderUi(<AiSettingsTab />);
    expect(await screen.findByTestId("ai-state")).toHaveTextContent("Aktiv");
    expect(screen.getByLabelText(/Auch sensible Daten erlauben/)).toBeChecked();
    await userEvent.click(screen.getByRole("button", { name: "Zustimmung widerrufen" }));
    await waitFor(() => expect(calls.some((c) => c.method === "DELETE" && c.path === "/ai/consent")).toBe(true));
    await waitFor(() => expect(screen.getByTestId("ai-state")).toHaveTextContent("Verfügbar, Zustimmung fehlt"));
    expect(screen.queryByRole("button", { name: "Zustimmung widerrufen" })).toBeNull();
  });

  it("schaltet sensible Daten einzeln ab", async () => {
    const calls = mockFetch((c) => (c.path === "/ai/status" ? status({}, { general: true, sensitive: true }) : {}));
    renderUi(<AiSettingsTab />);
    await userEvent.click(await screen.findByLabelText(/Auch sensible Daten erlauben/));
    await waitFor(() => expect(calls.find((c) => c.path === "/ai/consent")?.body).toEqual({ general: true, sensitive: false }));
  });
});

describe("Administration → KI", () => {
  const provider = { id: "p1", kind: "openai", name: "OpenAI", base_url: null, enabled: true, api_key_set: true, api_key_last4: "1234", model_count: 1, created_at: "" };
  const model = { id: "m1", provider_id: "p1", provider_name: "OpenAI", provider_kind: "openai", model_id: "gpt-x", display_name: "GPT X", enabled: true, price_input_per_mtok: 3, price_output_per_mtok: null };

  it("zeigt Schlüssel nur als gesetzt/letzte 4 Zeichen, testet die Verbindung und speichert Preise", async () => {
    const calls = mockFetch((c) => {
      if (c.path === "/admin/ai/providers" && c.method === "GET") return [provider];
      if (c.path === "/admin/ai/models" && c.method === "GET") return [model];
      if (c.path === "/admin/ai/settings") return { default_model_id: "m1", consent_text_version: "1" };
      if (c.path === "/admin/ai/providers/p1/test") return { ok: false, error: "unauthorized", message: "Der KI-Anbieter hat den API-Schlüssel abgelehnt (401/403).", message_en: "rejected" };
      if (c.path.startsWith("/admin/ai/usage")) return { group: "day", from: "", to: "", rows: [], totals: { calls: 0, input_tokens: 0, output_tokens: 0, cost: 0, calls_without_tokens: 0, calls_without_price: 0 } };
      return {};
    });
    renderUi(<AdminAiPanel />);
    expect(await screen.findByText(/Schlüssel gesetzt \(…1234\)/)).toBeInTheDocument();
    expect(document.body.textContent).not.toMatch(/sk-/);
    expect(screen.getByText("Standard")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: /Verbindung testen/ }));
    expect(await screen.findByText(/API-Schlüssel abgelehnt/)).toBeInTheDocument();
    const out = screen.getByLabelText(/Preis Ausgabe je 1 Mio\. Tokens \(GPT X\)/);
    await userEvent.type(out, "12,5");
    await userEvent.click(screen.getByRole("button", { name: /Preise speichern/ }));
    await waitFor(() => expect(calls.find((c) => c.method === "PATCH" && c.path === "/admin/ai/models/m1")?.body).toEqual({ price_input_per_mtok: 3, price_output_per_mtok: 12.5 }));
    await screen.findByText("Keine Nutzung im gewählten Zeitraum.");
  });

  it("legt einen Anbieter an (Schlüssel als Passwortfeld) und lehnt ungültige Preise ab", async () => {
    const calls = mockFetch((c) => {
      if (c.path === "/admin/ai/providers" && c.method === "GET") return [];
      if (c.path === "/admin/ai/models" && c.method === "GET") return [model];
      if (c.path === "/admin/ai/settings") return { default_model_id: null, consent_text_version: "1" };
      if (c.path.startsWith("/admin/ai/usage")) return { group: "day", from: "", to: "", rows: [], totals: { calls: 0, input_tokens: 0, output_tokens: 0, cost: 0, calls_without_tokens: 0, calls_without_price: 0 } };
      return {};
    });
    renderUi(<AdminAiPanel />);
    await screen.findByText(/Noch kein Anbieter eingerichtet/);
    const key = screen.getByLabelText("API-Schlüssel");
    expect(key).toHaveAttribute("type", "password");
    await userEvent.type(screen.getByLabelText("Bezeichnung"), "Mein OpenAI");
    await userEvent.type(key, "sk-geheim-1234");
    await userEvent.click(screen.getByRole("button", { name: "Anbieter hinzufügen" }));
    await waitFor(() => expect(calls.find((c) => c.method === "POST" && c.path === "/admin/ai/providers")?.body)
      .toEqual({ kind: "openai", name: "Mein OpenAI", base_url: null, api_key: "sk-geheim-1234" }));
    await userEvent.type(await screen.findByLabelText(/Preis Eingabe je 1 Mio\. Tokens \(GPT X\)/), "x");
    expect(await screen.findByRole("alert")).toHaveTextContent("Bitte eine Zahl");
    expect(screen.getByRole("button", { name: /Preise speichern/ })).toBeDisabled();
  });

  it("zeigt die Nutzung mit Summen im Schweizer Zahlenformat", async () => {
    mockFetch((c) => {
      if (c.path.startsWith("/admin/ai/usage")) return {
        group: "day", from: "2026-10-01", to: "2026-10-09",
        rows: [{ key: "2026-10-08", label: "2026-10-08", calls: 12, input_tokens: 1234567, output_tokens: 8900, cost: 3.4567, calls_without_tokens: 0, calls_without_price: 1 }],
        totals: { calls: 12, input_tokens: 1234567, output_tokens: 8900, cost: 3.4567, calls_without_tokens: 0, calls_without_price: 1 },
      };
      if (c.path === "/admin/ai/settings") return { default_model_id: null, consent_text_version: "1" };
      return [];
    });
    renderUi(<AdminAiPanel />);
    const table = await screen.findByRole("table", { name: "Nutzung" });
    expect(within(table).getByText("08.10.2026")).toBeInTheDocument();
    expect(within(table).getAllByText("1’234’567")).toHaveLength(2);
    expect(within(table).getAllByText("3.4567")).toHaveLength(2);
    expect(screen.getByText(/1 Aufrufe ohne Preis/)).toBeInTheDocument();
  });
});
