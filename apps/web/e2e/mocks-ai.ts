import type { Page, Route } from "@playwright/test";

const H = "HKQuantityTypeIdentifier";
export const MODEL = { id: "m1", name: "Test-Modell", provider_kind: "openai" };
export const PROVIDER: { id: string; kind: string; name: string; base_url: string | null; enabled: boolean; api_key_set: boolean; api_key_last4: string | null; model_count: number; created_at: string } = { id: "p1", kind: "openai", name: "OpenAI Test", base_url: null, enabled: true, api_key_set: true, api_key_last4: "1234", model_count: 1, created_at: "2026-10-01T00:00:00Z" };
export const ADMIN_MODEL = { id: "m1", provider_id: "p1", provider_name: "OpenAI Test", provider_kind: "openai", model_id: "gpt-test", display_name: "Test-Modell", enabled: true, price_input_per_mtok: 3, price_output_per_mtok: 15 };

export interface AiState {
  enabled: boolean; general: boolean; sensitive: boolean; failChat: boolean; reply?: string;
  cloudAvailable?: boolean; cloudVoice?: boolean; speechStatus?: number; speechTexts?: string[];
  messages: Array<{ id: string; role: string; content: string; tool_calls: unknown; created_at: string }>;
  conversations: Array<{ id: string; title: string; model_id: string; created_at: string; updated_at: string }>;
  providers: (typeof PROVIDER)[]; calls: string[]; bodies: Record<string, unknown>;
}

/** Zusatz-Routen für die KI. Nach `mockApi` aufrufen, damit sie Vorrang haben. */
export async function mockAi(page: Page, init: Partial<Pick<AiState, "enabled" | "general" | "sensitive" | "failChat" | "reply" | "cloudAvailable" | "speechStatus">> = {}): Promise<AiState> {
  const st: AiState = { enabled: true, general: false, sensitive: false, failChat: false, messages: [], conversations: [], providers: [{ ...PROVIDER }], calls: [], bodies: {}, ...init };
  st.speechTexts = [];
  const consent = () => ({ general: st.general, sensitive: st.sensitive, version: st.general ? "1" : null, text_version: "1", cloud_voice: !!st.cloudVoice });
  const ok = (route: Route, body: unknown, status = 200) => route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });

  await page.route("**/api/v1/ai/**", async (route) => {
    const req = route.request();
    const p = new URL(req.url()).pathname.replace("/api/v1", "");
    st.calls.push(`${req.method()} ${p}`);
    const body = req.postData() ? JSON.parse(req.postData()!) : undefined;
    if (body) st.bodies[`${req.method()} ${p}`] = body;
    if (p === "/ai/status") return ok(route, { enabled: st.enabled, consent: consent(), models: st.enabled ? [MODEL] : [], default_model_id: st.enabled ? "m1" : null, voice: { cloud_available: !!st.cloudAvailable, limit_reached: false } });
    if (p === "/ai/voice" && req.method() === "PUT") { st.cloudVoice = !!body.cloud; return ok(route, consent()); }
    if (p === "/ai/speech") {
      st.speechTexts!.push(String(body.text));
      if (st.speechStatus && st.speechStatus !== 200) return ok(route, { detail: "Das Monatslimit der Cloud-Stimme ist erreicht." }, st.speechStatus);
      return route.fulfill({ status: 200, contentType: "audio/mpeg", body: Buffer.from("ID3fake") });
    }
    if (p === "/ai/consent" && req.method() === "POST") { st.general = true; st.sensitive = !!body.sensitive; return ok(route, consent()); }
    if (p === "/ai/consent" && req.method() === "DELETE") { st.general = false; st.sensitive = false; return ok(route, consent()); }
    if (p === "/ai/conversations" && req.method() === "GET") return ok(route, st.conversations);
    if (p === "/ai/conversations" && req.method() === "POST") {
      const c = { id: "c1", title: "", model_id: "m1", created_at: "2026-10-09T08:00:00Z", updated_at: "2026-10-09T08:00:00Z" };
      st.conversations = [c];
      return ok(route, c, 201);
    }
    if (p === "/ai/conversations/c1/messages") {
      if (st.failChat) return ok(route, { detail: "Der KI-Anbieter ist nicht erreichbar. Bitte Adresse und Netzwerk prüfen." }, 502);
      const u = { id: "u1", role: "user", content: body.content, tool_calls: null, created_at: "2026-10-09T08:00:00Z" };
      const a = {
        id: "a1", role: "assistant", created_at: "2026-10-09T08:00:07Z",
        content: st.reply ?? "Im Jahr 2026 bist du **1’250 km** Rad gefahren (an 52 Tagen). Das ist eine Zusammenfassung deiner Workouts, keine Bewertung.",
        tool_calls: [{ name: "get_workouts_summary", arguments: { from: "2026-01-01", to: "2026-10-09", activity: "cycling" }, ok: true },
          { name: "get_series", arguments: { type: `${H}StepCount`, from: "2026-09-01", to: "2026-09-30" }, ok: false, code: "not_released" }],
      };
      st.messages = [u, a];
      st.conversations = [{ id: "c1", title: String(body.content).slice(0, 60), model_id: "m1", created_at: u.created_at, updated_at: a.created_at }];
      return ok(route, { user_message: u, assistant_message: a, conversation: st.conversations[0] });
    }
    if (p === "/ai/conversations/c1" && req.method() === "GET") return ok(route, { ...st.conversations[0], messages: st.messages });
    return ok(route, { detail: `unmocked ${p}` }, 404);
  });

  await page.route("**/api/v1/admin/ai/**", async (route) => {
    const req = route.request();
    const url = new URL(req.url());
    const p = url.pathname.replace("/api/v1", "");
    st.calls.push(`${req.method()} ${p}`);
    const body = req.postData() ? JSON.parse(req.postData()!) : undefined;
    if (body) st.bodies[`${req.method()} ${p}`] = body;
    if (p === "/admin/ai/providers" && req.method() === "GET") return ok(route, st.providers);
    if (p === "/admin/ai/providers" && req.method() === "POST") {
      st.providers.push({ ...PROVIDER, id: "p2", name: body.name, kind: body.kind, api_key_set: !!body.api_key, api_key_last4: body.api_key ? String(body.api_key).slice(-4) : null, model_count: 0 });
      return ok(route, st.providers.at(-1), 201);
    }
    if (p === "/admin/ai/providers/p1/test") return ok(route, { ok: true, model_count: 14 });
    if (p === "/admin/ai/models") return ok(route, [ADMIN_MODEL]);
    if (p === "/admin/ai/settings") return ok(route, { default_model_id: "m1", consent_text_version: "1" });
    if (p === "/admin/ai/usage") {
      const g = url.searchParams.get("group");
      const row = g === "user" ? { key: "u1", label: "Rolf" } : g === "model" ? { key: "m", label: "Test-Modell (openai)" } : { key: "2026-10-08", label: "2026-10-08" };
      return ok(route, { group: g, from: "2026-09-10", to: "2026-10-09",
        rows: [{ ...row, calls: 12, input_tokens: 1234567, output_tokens: 8900, cost: 3.7037, calls_without_tokens: 0, calls_without_price: 0 }],
        totals: { calls: 12, input_tokens: 1234567, output_tokens: 8900, cost: 3.7037, calls_without_tokens: 0, calls_without_price: 0 } });
    }
    return ok(route, { detail: `unmocked ${p}` }, 404);
  });
  return st;
}
