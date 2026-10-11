// Reine Logik (ohne React), gut testbar.
import type { AiStatus, ProviderKind, ToolTraceEntry } from "./api";

export type AssistantState = "loading" | "disabled" | "needs_consent" | "ready";

export function assistantState(status: AiStatus | undefined): AssistantState {
  if (!status) return "loading";
  if (!status.enabled || status.models.length === 0) return "disabled";
  return status.consent.general ? "ready" : "needs_consent";
}

/** Eindeutige Anbieterarten der aktiven Modelle (für den Zustimmungstext). */
export function providerKinds(status: AiStatus | undefined): ProviderKind[] {
  return [...new Set((status?.models ?? []).map((m) => m.provider_kind))];
}

export const EXAMPLE_KEYS = ["weight", "sleep", "restingHr", "cycling", "sleepHrv", "fitness"] as const;

export type ConsentDraft = { understood: boolean; sensitive: boolean };
export const canGrant = (d: ConsentDraft) => d.understood;

/** Kurze, sprachneutrale Zusammenfassung der Argumente eines Werkzeugaufrufs für die Anzeige. */
export function traceArgs(call: ToolTraceEntry, nameOf: (id: string) => string, formatDay: (d: string) => string): string[] {
  const a = call.arguments ?? {};
  const out: string[] = [];
  const str = (v: unknown) => (typeof v === "string" ? v : null);
  for (const k of ["type", "type_a", "type_b"]) {
    const v = str(a[k]);
    if (v) out.push(nameOf(v));
  }
  if (Array.isArray(a.types)) out.push(...a.types.filter((x): x is string => typeof x === "string").map(nameOf));
  const from = str(a.from) ?? str(a.a_from), to = str(a.to) ?? str(a.a_to);
  if (from || to) out.push(`${from ? formatDay(from) : "…"} – ${to ? formatDay(to) : "…"}`);
  const bFrom = str(a.b_from), bTo = str(a.b_to);
  if (bFrom && bTo) out.push(`${formatDay(bFrom)} – ${formatDay(bTo)}`);
  const act = str(a.activity);
  if (act) out.push(act);
  return out;
}

export const toolStatusKey = (call: ToolTraceEntry): "ok" | "notReleased" | "failed" =>
  call.ok ? "ok" : call.code === "not_released" ? "notReleased" : "failed";

/** Sehr kleiner, sicherer Markdown-Teil: Absätze, Listen, **fett**. Kein HTML. */
export type Block = { kind: "p"; text: string } | { kind: "ul"; items: string[] } | { kind: "ol"; items: string[] } | { kind: "viz"; id: string };
/** Erklärgrafiken, die der Coach mit [[viz:<id>]] einblenden darf (Liste wie in `components/coach/visuals/Viz.tsx`). */
const VIZ_MARKERS = ["form", "recovery", "hrv", "sleep", "load"];
export const MAX_VIZ = 2;
export function parseBlocks(src: string): Block[] {
  const blocks: Block[] = [];
  let para: string | null = null;
  let list: { kind: "ul" | "ol"; items: string[] } | null = null;
  const pending: string[] = [];
  const seen = new Set<string>();
  const flush = () => {
    if (para !== null) blocks.push({ kind: "p", text: para });
    if (list) blocks.push(list);
    para = null; list = null;
  };
  const emitViz = () => { for (const id of pending.splice(0)) blocks.push({ kind: "viz", id }); };
  for (const raw of src.replace(/\r/g, "").split("\n")) {
    // Marker herauslösen: bekannte Kennungen (höchstens MAX_VIZ, je einmal) werden Grafiken, alles andere verschwindet.
    const line = raw.replace(/\[\[viz:([A-Za-z0-9_-]{1,24})\]\]/g, (_m, id: string) => {
      if (VIZ_MARKERS.includes(id) && !seen.has(id) && seen.size < MAX_VIZ) { seen.add(id); pending.push(id); }
      return "";
    }).replace(/\[\[[^\]]*\]\]/g, "").trimEnd();
    if (raw.trim() && !line.trim()) { flush(); emitViz(); continue; }
    const ul = /^\s*[-*•]\s+(.*)$/.exec(line), ol = /^\s*\d+[.)]\s+(.*)$/.exec(line);
    if (!line.trim()) { flush(); emitViz(); continue; }
    const m = ul ?? ol;
    if (m) {
      const kind = ul ? "ul" : "ol";
      if (!list || list.kind !== kind) { flush(); list = { kind, items: [] }; }
      list.items.push(m[1]);
    } else if (para !== null) para += `\n${line.trim()}`;
    else { flush(); para = line.trim(); }
  }
  flush();
  emitViz();
  return blocks;
}

/** Zerlegt Text in Segmente für **fett**. */
export function parseInline(text: string): { bold: boolean; text: string }[] {
  return text.split(/(\*\*[^*]+\*\*)/g).filter(Boolean).map((s) =>
    s.startsWith("**") && s.endsWith("**") && s.length > 4 ? { bold: true, text: s.slice(2, -2) } : { bold: false, text: s });
}

/** Preis-Eingabe (Schweizer/englische Schreibweise) -> Zahl oder null (leer). NaN bei ungültig. */
export function parsePrice(v: string): number | null {
  const s = v.trim().replace(/[’'\s]/g, "").replace(",", ".");
  if (s === "") return null;
  const n = Number(s);
  return Number.isFinite(n) && n >= 0 ? n : Number.NaN;
}
