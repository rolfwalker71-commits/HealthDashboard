/** Zieladresse aus einer Push-Nutzlast: nur interne Pfade (kein «//», kein Schema), sonst die Benachrichtigungszentrale. */
export function pushTarget(url: unknown): string {
  return typeof url === "string" && /^\/(?!\/)[\w\-./?=&%#]*$/.test(url) ? url : "/benachrichtigungen";
}

export interface PushPayload { title: string; body: string; tag: string; url: string }

export function parsePushPayload(raw: unknown): PushPayload {
  const o = (raw && typeof raw === "object" ? raw : {}) as Record<string, unknown>;
  return {
    title: typeof o.title === "string" && o.title ? o.title.slice(0, 120) : "Health Analytics",
    body: typeof o.body === "string" ? o.body.slice(0, 300) : "",
    tag: typeof o.tag === "string" && o.tag ? o.tag.slice(0, 40) : "health",
    url: pushTarget(o.url),
  };
}
