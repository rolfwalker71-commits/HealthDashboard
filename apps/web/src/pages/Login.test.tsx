import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import "../i18n";
import i18n from "../i18n";
import { AuthProvider } from "../lib/auth";
import { LoginPage } from "./AuthPages";

const json = (b: unknown, status = 200) => new Response(JSON.stringify(b), { status, headers: { "Content-Type": "application/json" } });
const me = { id: "1", email: "a@example.com", display_name: "A", role: "member", locale: "de-CH", timezone: "Europe/Zurich", is_active: true, created_at: "" };

function setup(handler: (url: string) => Response) {
  const fetchMock = vi.fn(async (url: string, _init?: RequestInit) => { void _init; return handler(url); });
  vi.stubGlobal("fetch", fetchMock);
  render(
    <QueryClientProvider client={new QueryClient()}><MemoryRouter initialEntries={["/login"]}>
      <AuthProvider><Routes><Route path="/login" element={<LoginPage />} /><Route path="/" element={<p>Start</p>} /></Routes></AuthProvider>
    </MemoryRouter></QueryClientProvider>,
  );
  return fetchMock;
}
afterEach(() => vi.unstubAllGlobals());

describe("Anmeldung", () => {
  beforeAll(() => i18n.changeLanguage("de"));

  it("meldet an und leitet auf das Dashboard weiter", async () => {
    const f = setup((u) => (u.endsWith("/auth/web/refresh") ? json({ detail: "x" }, 401) : u.endsWith("/auth/web/login") ? json({ access_token: "T", expires_in: 900 }) : json(me)));
    await userEvent.type(await screen.findByLabelText("E-Mail"), "a@example.com");
    await userEvent.type(screen.getByLabelText("Passwort"), "geheim-geheim-1");
    await userEvent.click(screen.getByRole("button", { name: "Anmelden" }));
    await screen.findByText("Start");
    const loginCall = f.mock.calls.find((c) => String(c[0]).endsWith("/auth/web/login"))!;
    expect(JSON.parse((loginCall[1] as RequestInit).body as string)).toEqual({ email: "a@example.com", password: "geheim-geheim-1" });
  });

  it("zeigt die Fehlermeldung des Servers", async () => {
    setup((u) => (u.endsWith("/auth/web/login") ? json({ detail: "E-Mail oder Passwort ist falsch." }, 401) : json({ detail: "x" }, 401)));
    await userEvent.type(await screen.findByLabelText("E-Mail"), "a@example.com");
    await userEvent.type(screen.getByLabelText("Passwort"), "falsch");
    await userEvent.click(screen.getByRole("button", { name: "Anmelden" }));
    await waitFor(() => expect(screen.getByRole("alert")).toHaveTextContent("E-Mail oder Passwort ist falsch."));
  });

  it("bietet keine Selbstregistrierung an", async () => {
    setup(() => json({ detail: "x" }, 401));
    await screen.findByLabelText("E-Mail");
    expect(screen.queryByText(/registrieren/i)).toBeNull();
    expect(screen.getByText(/nur per Einladung/)).toBeInTheDocument();
  });
});
