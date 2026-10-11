// Sprachausgabe des Coaches über die Browser-Stimme (Web Speech API): lokal, kostenlos, kein Text verlässt das Gerät.
import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "./api";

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

const SILENT_WAV = "data:audio/wav;base64,UklGRiQAAABXQVZFZm10IBAAAAABAAEAESsAACJWAAACABAAZGF0YQAAAAA=";
const CLOUD_CHUNK = 450;

export interface SpeechOptions {
  /** Cloud-Stimme nutzen (eigene Zustimmung und eingerichtet). Bei jedem Fehler fällt die Ausgabe auf die Browser-Stimme zurück. */
  cloud?: boolean;
  /** Wird bei einem Fehler der Cloud-Stimme gerufen (z. B. Limit erreicht), damit die Oberfläche den Status neu lädt. */
  onCloudError?: (e: unknown) => void;
}

/** Liest Text stückweise vor (Browser-Stimme oder Cloud-Stimme). `activeId` nennt die Nachricht, die gerade gesprochen wird. */
export function useSpeech(lang: "de" | "en", rate = 1, opts: SpeechOptions = {}) {
  const browser = isSpeechSupported();
  const cloud = !!opts.cloud;
  const supported = browser || cloud;
  const [speaking, setSpeaking] = useState(false);
  const [activeId, setActiveId] = useState<string | null>(null);
  const run = useRef(0);
  const voices = useRef<SpeechSynthesisVoice[]>([]);
  const audio = useRef<HTMLAudioElement | null>(null);
  const onCloudError = useRef(opts.onCloudError);
  onCloudError.current = opts.onCloudError;

  const halt = useCallback(() => {
    run.current++;
    if (browser) window.speechSynthesis.cancel();
    const a = audio.current;
    if (a) { a.onended = null; a.onerror = null; a.pause(); }
  }, [browser]);

  useEffect(() => {
    if (!browser) return;
    const load = () => { voices.current = window.speechSynthesis.getVoices(); };
    load();
    window.speechSynthesis.addEventListener?.("voiceschanged", load);
    return () => { window.speechSynthesis.removeEventListener?.("voiceschanged", load); };
  }, [browser]);
  useEffect(() => halt, [halt]); // beim Verlassen verstummen

  const stop = useCallback(() => { halt(); setSpeaking(false); setActiveId(null); }, [halt]);

  const speakBrowser = useCallback((chunks: string[], token: number, id: string | null) => {
    if (!browser || !chunks.length) { if (run.current === token) { setSpeaking(false); setActiveId(null); } return; }
    window.speechSynthesis.cancel();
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
  }, [browser, lang, rate]);

  const speakCloud = useCallback(async (text: string, token: number, id: string | null) => {
    const chunks = splitForSpeech(text, CLOUD_CHUNK);
    const a = audio.current ?? (audio.current = new Audio());
    const fetchChunk = (k: number) => api<Blob>("/ai/speech", { body: { text: chunks[k], lang, rate }, as: "blob" });
    setSpeaking(true); setActiveId(id);
    let next = fetchChunk(0);
    next.catch(() => undefined); // Fehler werden unten behandelt
    for (let i = 0; i < chunks.length; i++) {
      let blob: Blob;
      try { blob = await next; } catch (e) {
        if (run.current !== token) return;
        onCloudError.current?.(e);
        speakBrowser(chunks.slice(i), token, id); // Rückfall: Rest mit der Browser-Stimme
        return;
      }
      if (run.current !== token) return;
      if (i + 1 < chunks.length) { next = fetchChunk(i + 1); next.catch(() => undefined); }
      const url = URL.createObjectURL(blob);
      try {
        await new Promise<void>((resolve, reject) => {
          a.onended = () => resolve();
          a.onerror = () => reject(new Error("audio"));
          a.src = url;
          a.play().catch(reject);
        });
      } catch {
        URL.revokeObjectURL(url);
        if (run.current !== token) return;
        speakBrowser(chunks.slice(i), token, id);
        return;
      }
      URL.revokeObjectURL(url);
      if (run.current !== token) return;
    }
    if (run.current === token) { setSpeaking(false); setActiveId(null); }
  }, [lang, rate, speakBrowser]);

  const speak = useCallback((text: string, id: string | null = null) => {
    if (!supported) return;
    const clean = cleanForSpeech(text, lang);
    halt();
    const token = ++run.current;
    if (!clean) { setSpeaking(false); setActiveId(null); return; }
    if (cloud) void speakCloud(clean, token, id);
    else speakBrowser(splitForSpeech(clean), token, id);
  }, [supported, cloud, lang, halt, speakCloud, speakBrowser]);

  /** iOS erlaubt Sprache und Ton erst nach einer Geste: beim Absenden einmal «aufwecken», damit die Antwort später sprechen darf. */
  const unlock = useCallback(() => {
    if (cloud) {
      const a = audio.current ?? (audio.current = new Audio());
      a.src = SILENT_WAV;
      void a.play().catch(() => undefined);
    } else if (browser) {
      const u = new SpeechSynthesisUtterance(" ");
      u.volume = 0;
      window.speechSynthesis.speak(u);
    }
  }, [cloud, browser]);

  return { supported, speaking, activeId, speak, stop, unlock };
}
