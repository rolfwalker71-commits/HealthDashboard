// Sprachausgabe des Coaches über die Browser-Stimme (Web Speech API): lokal, kostenlos, kein Text verlässt das Gerät.
import { useCallback, useEffect, useRef, useState } from "react";

const AUTO_KEY = "hd.coach.speak", RATE_KEY = "hd.coach.rate";
export const RATES = [0.9, 1, 1.15] as const;

export const isSpeechSupported = (): boolean =>
  typeof window !== "undefined" && "speechSynthesis" in window && typeof SpeechSynthesisUtterance !== "undefined";

/** Text für die Stimme: ohne Markdown, Grafik-Marker und Webadressen; Einheiten ausgeschrieben, Zahlen ohne Tausenderzeichen. */
export function cleanForSpeech(src: string, lang: "de" | "en" = "de"): string {
  const per = lang === "de" ? " pro Minute" : " per minute", pct = lang === "de" ? " Prozent" : " percent";
  return src
    .replace(/\[\[[^\]]*\]\]/g, " ")
    .replace(/https?:\/\/\S+/g, " ")
    .replace(/[ \t]+\n/g, "\n")
    .replace(/\*\*([^*]+)\*\*/g, "$1")
    .replace(/[*_`#>]+/g, "")
    .replace(/^\s*[-•]\s+/gm, "")
    .replace(/^\s*\d+[.)]\s+/gm, "")
    .replace(/(\d)[’'](?=\d{3})/g, "$1")
    .replace(/\s?\/min\b/g, per)
    .replace(/\s?%/g, pct)
    .replace(/([^.!?:;\n])[ \t]*\n+[ \t]*/g, "$1. ")
    .replace(/\s*\n+\s*/g, " ")
    .replace(/\s{2,}/g, " ")
    .trim();
}

/** Teilt in kurze Sätze/Stücke: Manche Browser brechen lange Äusserungen nach rund 15 Sekunden ab. */
export function splitForSpeech(text: string, max = 200): string[] {
  const out: string[] = [];
  let cur = "";
  const push = (s: string) => { if (s.trim()) out.push(s.trim()); };
  for (const sentence of text.split(/(?<=[.!?])\s+/)) {
    if (sentence.length > max) {
      push(cur); cur = "";
      let rest = sentence;
      while (rest.length > max) {
        const cut = Math.max(rest.lastIndexOf(", ", max), rest.lastIndexOf(" ", max));
        const at = cut > 40 ? cut + 1 : max;
        push(rest.slice(0, at)); rest = rest.slice(at);
      }
      cur = rest;
    } else if ((cur + " " + sentence).trim().length > max) {
      push(cur); cur = sentence;
    } else cur = (cur + " " + sentence).trim();
  }
  push(cur);
  return out;
}

/** Beste Stimme für die Sprache: genaue Region vor beliebiger Region, hochwertige Stimmen zuerst. */
export function pickVoice(voices: Pick<SpeechSynthesisVoice, "lang" | "name">[], lang: "de" | "en"): (typeof voices)[number] | null {
  const order = lang === "de" ? ["de-CH", "de-DE", "de-AT"] : ["en-GB", "en-US"];
  const fine = /premium|enhanced|neural|natural|siri/i;
  const norm = (l: string) => l.replace("_", "-");
  const rank = (v: { lang: string; name: string }) => {
    const l = norm(v.lang);
    const exact = order.findIndex((o) => l.toLowerCase() === o.toLowerCase());
    return (exact >= 0 ? exact : order.length) * 2 + (fine.test(v.name) ? 0 : 1);
  };
  const cands = voices.filter((v) => norm(v.lang).toLowerCase().startsWith(lang));
  return cands.length ? [...cands].sort((a, b) => rank(a) - rank(b))[0] : null;
}

function read(key: string): string | null { try { return localStorage.getItem(key); } catch { return null; } }
function write(key: string, v: string) { try { localStorage.setItem(key, v); } catch { /* privater Modus */ } }

/** Eingestellt wird im Browser gemerkt (Vorlesen automatisch, Tempo). */
export function useSpeechPrefs() {
  const [auto, setAutoState] = useState(() => read(AUTO_KEY) === "1");
  const [rate, setRateState] = useState(() => { const r = Number(read(RATE_KEY)); return (RATES as readonly number[]).includes(r) ? r : 1; });
  return {
    auto, rate,
    setAuto: (v: boolean) => { setAutoState(v); write(AUTO_KEY, v ? "1" : "0"); },
    setRate: (v: number) => { setRateState(v); write(RATE_KEY, String(v)); },
  };
}

/** Liest Text stückweise vor. `activeId` nennt die Nachricht, die gerade gesprochen wird. */
export function useSpeech(lang: "de" | "en", rate = 1) {
  const supported = isSpeechSupported();
  const [speaking, setSpeaking] = useState(false);
  const [activeId, setActiveId] = useState<string | null>(null);
  const run = useRef(0);
  const voices = useRef<SpeechSynthesisVoice[]>([]);

  useEffect(() => {
    if (!supported) return;
    const load = () => { voices.current = window.speechSynthesis.getVoices(); };
    load();
    window.speechSynthesis.addEventListener?.("voiceschanged", load);
    return () => { window.speechSynthesis.removeEventListener?.("voiceschanged", load); run.current++; window.speechSynthesis.cancel(); };
  }, [supported]);

  const stop = useCallback(() => {
    if (!supported) return;
    run.current++;
    window.speechSynthesis.cancel();
    setSpeaking(false); setActiveId(null);
  }, [supported]);

  const speak = useCallback((text: string, id: string | null = null) => {
    if (!supported) return;
    const chunks = splitForSpeech(cleanForSpeech(text, lang));
    window.speechSynthesis.cancel();
    const token = ++run.current;
    if (!chunks.length) { setSpeaking(false); setActiveId(null); return; }
    const voice = pickVoice(voices.current, lang) as SpeechSynthesisVoice | null;
    const done = () => { if (run.current === token) { setSpeaking(false); setActiveId(null); } };
    chunks.forEach((c, i) => {
      const u = new SpeechSynthesisUtterance(c);
      u.lang = voice?.lang ?? (lang === "de" ? "de-CH" : "en-GB");
      if (voice) u.voice = voice;
      u.rate = rate;
      if (i === 0) u.onstart = () => { if (run.current === token) { setSpeaking(true); setActiveId(id); } };
      u.onend = i === chunks.length - 1 ? done : null;
      u.onerror = done;
      window.speechSynthesis.speak(u);
    });
  }, [supported, lang, rate]);

  /** iOS erlaubt Sprache erst nach einer Geste: beim Absenden einmal «aufwecken», damit die Antwort später sprechen darf. */
  const unlock = useCallback(() => {
    if (!supported) return;
    const u = new SpeechSynthesisUtterance(" ");
    u.volume = 0;
    window.speechSynthesis.speak(u);
  }, [supported]);

  return { supported, speaking, activeId, speak, stop, unlock };
}
