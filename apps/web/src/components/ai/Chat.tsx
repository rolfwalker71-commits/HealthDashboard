import { Loader2, Send, Square, Volume2 } from "lucide-react";
import { useEffect, useRef, useState, type FormEvent, type KeyboardEvent } from "react";
import { useTranslation } from "react-i18next";
import { useQueryClient } from "@tanstack/react-query";
import { Button, ErrorBox, Select } from "../ui";
import { CoachAvatar, type AvatarState } from "../coach/CoachAvatar";
import { currentLang } from "../../i18n";
import { ApiError } from "../../lib/api";
import { RATES, useSpeech, useSpeechPrefs } from "../../lib/speech";
import { useAuth } from "../../lib/auth";
import { formatDateTime } from "../../lib/format";
import { aiKeys, useCloudVoice, useConversation, useSendMessage, type AiContext, type AiMessage, type AiPersona, type AiStatus } from "./api";
import { EXAMPLE_KEYS } from "./logic";
import { Markdown } from "./Markdown";
import { ToolTrace } from "./ToolTrace";

function Bubble({ m, tz, coach, speech }: {
  m: AiMessage; tz?: string; coach?: boolean;
  speech?: { supported: boolean; activeId: string | null; speak: (text: string, id: string) => void; stop: () => void };
}) {
  const { t } = useTranslation();
  const mine = m.role === "user";
  return (
    <li className={`flex ${mine ? "justify-end" : "justify-start"}`}>
      <div className={`max-w-[92%] rounded-[20px] px-4 py-3 sm:max-w-[84%] ${mine ? "btn-grad" : coach ? "" : "surface"}`}
        style={!mine && coach ? { background: "var(--surface-2)" } : undefined}>
        <span className="sr-only">{mine ? t("ai.chat.you") : t(coach ? "coach.name" : "ai.chat.assistant")}: </span>
        {mine ? <p className="whitespace-pre-line break-words text-sm">{m.content}</p> : <Markdown text={m.content} />}
        {!mine && m.tool_calls && <ToolTrace calls={m.tool_calls} />}
        {!mine && speech?.supported && m.id !== "pending" && (
          speech.activeId === m.id ? (
            <button type="button" onClick={speech.stop} className="hover-bg mt-1 inline-flex min-h-9 items-center gap-1.5 rounded-full px-3 text-xs font-semibold">
              <Square className="size-3.5" aria-hidden />{t("coach.speech.stop")}
            </button>
          ) : (
            <button type="button" onClick={() => speech.speak(m.content, m.id)} className="hover-bg mt-1 inline-flex min-h-9 items-center gap-1.5 rounded-full px-3 text-xs font-semibold">
              <Volume2 className="size-3.5" aria-hidden />{t("coach.speech.read")}
            </button>
          )
        )}
        {m.created_at && <p className={`mt-1 text-[11px] ${mine ? "opacity-70" : "muted"}`}>{formatDateTime(m.created_at, tz)}</p>}
      </div>
    </li>
  );
}

export interface ChatProps {
  status: AiStatus;
  conversationId: string | null;
  onSelect: (id: string) => void;
  persona?: AiPersona;
  context?: AiContext;
  /** Startfragen statt der allgemeinen Beispiele. */
  starters?: string[];
  /** Wird einmal pro `nonce` automatisch gesendet (z. B. «Erkläre mir …» aus einer Erklärung). */
  initialPrompt?: { text: string; nonce: number } | null;
  variant?: "page" | "panel";
}

export function Chat({ status, conversationId, onSelect, persona = "assistant", context, starters, initialPrompt, variant = "page" }: ChatProps) {
  const { t } = useTranslation();
  const { user } = useAuth();
  const qc = useQueryClient();
  const detail = useConversation(conversationId);
  const send = useSendMessage();
  const [text, setText] = useState("");
  const [modelId, setModelId] = useState<string>(status.default_model_id ?? status.models[0]?.id ?? "");
  const [pending, setPending] = useState<string | null>(null);
  const end = useRef<HTMLDivElement>(null);
  const prefs = useSpeechPrefs();
  const cloudVoice = useCloudVoice();
  const [askCloud, setAskCloud] = useState(false);
  const cloudAvailable = !!status.voice?.cloud_available;
  const cloudOn = cloudAvailable && !!status.consent.cloud_voice && !status.voice?.limit_reached;
  const speech = useSpeech(currentLang(), prefs.rate, { cloud: cloudOn, onCloudError: () => void qc.invalidateQueries({ queryKey: aiKeys.status }) });
  const sentNonce = useRef<number | null>(null);
  const messages = detail.data?.messages ?? [];
  const coach = persona === "coach";
  const panel = variant === "panel";

  useEffect(() => { end.current?.scrollIntoView?.({ block: "end" }); }, [messages.length, pending]);
  useEffect(() => { // Konversation merkt sich ihr Modell
    const m = detail.data?.model_id;
    if (m && status.models.some((x) => x.id === m)) setModelId(m);
  }, [detail.data?.model_id, status.models]);

  function submit(content: string) {
    const c = content.trim();
    if (!c || send.isPending) return;
    setPending(c);
    setText("");
    speech.stop();
    if (coach && prefs.auto) speech.unlock(); // iOS: Sprache braucht eine Geste, das Absenden ist sie
    send.mutate({ conversationId, content: c, modelId: modelId || null, lang: currentLang(), persona, context }, {
      onSuccess: (r) => {
        setPending(null);
        if (!conversationId) onSelect(r.conversationId);
        if (coach && prefs.auto) speech.speak(r.assistant_message.content, r.assistant_message.id);
      },
      onError: (e) => {
        setPending(null);
        setText(c); // Eingabe nicht verlieren
        if (e instanceof ApiError && (e.status === 403 || e.status === 409)) void qc.invalidateQueries({ queryKey: aiKeys.status });
      },
    });
  }
  useEffect(() => {
    if (initialPrompt && sentNonce.current !== initialPrompt.nonce && !send.isPending && !(conversationId && detail.isPending)) {
      sentNonce.current = initialPrompt.nonce;
      submit(initialPrompt.text);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [initialPrompt?.nonce, detail.isPending]);

  const onSubmit = (e: FormEvent) => { e.preventDefault(); submit(text); };
  const onKey = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); submit(text); }
  };
  const empty = !messages.length && !pending;
  const startList = starters ?? EXAMPLE_KEYS.map((k) => t(`ai.examples.${k}`));
  const avatar: AvatarState = send.isPending ? "thinking" : speech.speaking ? "speaking" : "idle";

  return (
    <div className={`flex flex-col gap-3 ${panel ? "min-h-full" : "min-h-[60vh]"}`}>
      <p className="rounded-2xl px-3.5 py-2.5 text-xs" style={{ background: "color-mix(in srgb, var(--warn) 14%, var(--surface))", color: "var(--text)" }}>
        <strong>{t("ai.noDiagnosis")}</strong> {t("ai.disclaimer")}
      </p>
      {coach && (
        <div className="flex flex-wrap items-center gap-3 rounded-2xl p-3" style={{ background: "var(--surface-2)" }}>
          <CoachAvatar state={avatar} />
          <div className="min-w-0 flex-1 space-y-1.5">
            <p role="status" className="text-sm font-semibold">{t(`coach.avatar.${avatar}`)}</p>
            {speech.supported ? (
              <div className="flex flex-wrap items-center gap-x-4 gap-y-1">
                {cloudAvailable && (
                  <label className="flex min-h-9 items-center gap-2 text-xs">
                    <input type="checkbox" checked={!!status.consent.cloud_voice} disabled={cloudVoice.isPending}
                      onChange={(e) => { if (e.target.checked) setAskCloud(true); else { setAskCloud(false); cloudVoice.mutate(false); speech.stop(); } }}
                      className="size-4 accent-[var(--accent)]" />{t("coach.speech.cloud")}
                  </label>
                )}
                <label className="flex min-h-9 items-center gap-2 text-xs">
                  <input type="checkbox" checked={prefs.auto} onChange={(e) => { prefs.setAuto(e.target.checked); if (!e.target.checked) speech.stop(); }}
                    className="size-4 accent-[var(--accent)]" />{t("coach.speech.auto")}
                </label>
                <label className="flex min-h-9 items-center gap-2 text-xs">
                  {t("coach.speech.rate")}
                  <select value={prefs.rate} onChange={(e) => prefs.setRate(Number(e.target.value))} className="rounded-lg border bg-[var(--surface)] px-2 py-1 text-xs"
                    style={{ borderColor: "var(--border)" }}>
                    {RATES.map((r, i) => <option key={r} value={r}>{t(`coach.speech.${["slow", "normal", "fast"][i]}`)}</option>)}
                  </select>
                </label>
              </div>
            ) : <p className="muted text-xs">{t("coach.speech.unsupported")}</p>}
            {askCloud && !status.consent.cloud_voice && (
              <div className="space-y-2 rounded-xl p-3 text-xs" style={{ background: "var(--surface)" }} role="group" aria-label={t("coach.speech.cloud")}>
                <p>{t("coach.speech.cloudAsk")}</p>
                <div className="flex flex-wrap gap-2">
                  <Button type="button" disabled={cloudVoice.isPending} onClick={() => cloudVoice.mutate(true, { onSuccess: () => setAskCloud(false) })}>{t("coach.speech.cloudOk")}</Button>
                  <Button type="button" variant="secondary" onClick={() => setAskCloud(false)}>{t("coach.speech.cloudCancel")}</Button>
                </div>
              </div>
            )}
            {status.consent.cloud_voice && status.voice?.limit_reached && <p className="muted text-xs">{t("coach.speech.cloudLimit")}</p>}
            {cloudVoice.isError && <ErrorBox error={cloudVoice.error} />}
          </div>
          {speech.speaking && (
            <Button type="button" variant="secondary" onClick={speech.stop}><Square className="size-4" aria-hidden />{t("coach.speech.stop")}</Button>
          )}
        </div>
      )}
      <div className="min-h-0 flex-1 space-y-3">
        {detail.isError && <ErrorBox error={detail.error} />}
        {empty && !(conversationId && detail.isPending) && (
          <div className="space-y-3">
            <p className="muted text-sm">{t(coach ? "coach.startersIntro" : "ai.chat.examplesIntro")}</p>
            <ul className={`grid gap-2 ${panel ? "" : "sm:grid-cols-2"}`}>
              {startList.map((q) => (
                <li key={q}>
                  <button type="button" disabled={send.isPending} onClick={() => submit(q)}
                    className="hover-bg min-h-11 w-full rounded-2xl px-4 py-2.5 text-left text-sm font-medium" style={{ background: "var(--surface-2)" }}>
                    {q}
                  </button>
                </li>
              ))}
            </ul>
          </div>
        )}
        <ol role="log" aria-live="polite" aria-label={t("ai.chat.log")} className="space-y-3">
          {messages.map((m) => <Bubble key={m.id} m={m} tz={user?.timezone} coach={coach} speech={speech} />)}
          {pending && <Bubble m={{ id: "pending", role: "user", content: pending, tool_calls: null, created_at: "" }} coach={coach} />}
        </ol>
        {send.isPending && (
          <div role="status" className="muted flex items-center gap-2 text-sm">
            <Loader2 className="size-4 animate-spin" aria-hidden />{t(coach ? "coach.thinking" : "ai.chat.thinking")}
          </div>
        )}
        {send.isError && (
          <div className="space-y-1">
            <ErrorBox error={send.error} />
            <p className="muted text-xs">{t("ai.chat.errorHint")}</p>
          </div>
        )}
        <div ref={end} />
      </div>
      {!coach && (
        <div className="flex flex-wrap items-center gap-2" role="group" aria-label={t("chips.title")}>
          {(["sleep", "hr", "training", "weight"] as const).map((k) => (
            <button key={k} type="button" disabled={send.isPending} onClick={() => submit(t(`chips.${k}`))}
              className="hover-bg rounded-full border px-3 py-1 text-xs" style={{ borderColor: "var(--border-strong)" }}>{t(`chips.${k}`)}</button>
          ))}
        </div>
      )}
      <form onSubmit={onSubmit} className={`sticky bottom-0 space-y-2 rounded-[20px] p-3 ${panel ? "" : "surface"}`} style={panel ? { background: "var(--surface-2)" } : undefined}>
        <label className="block text-sm">
          <span className="sr-only">{t("ai.chat.inputLabel")}</span>
          <textarea value={text} onChange={(e) => setText(e.target.value)} onKeyDown={onKey} rows={2} maxLength={4000}
            placeholder={t(coach ? "coach.placeholder" : "ai.chat.placeholder")} aria-label={t("ai.chat.inputLabel")} disabled={send.isPending}
            className="min-h-11 w-full resize-y rounded-xl border bg-[var(--surface)] px-3 py-2 text-base" style={{ borderColor: "var(--border)" }} />
        </label>
        <div className="flex flex-wrap items-center justify-between gap-2">
          {status.models.length > 1 ? (
            <div className="min-w-40"><Select label={t("ai.chat.model")} value={modelId} onChange={(e) => setModelId(e.target.value)}>
              {status.models.map((m) => <option key={m.id} value={m.id}>{m.name}</option>)}
            </Select></div>
          ) : <span className="muted text-xs">{t("ai.chat.modelFixed", { name: status.models[0]?.name ?? "" })}</span>}
          <Button type="submit" disabled={!text.trim() || send.isPending}><Send className="size-4" aria-hidden />{t("ai.chat.send")}</Button>
        </div>
        <p className="muted text-xs">{t("ai.chat.hint")}</p>
      </form>
    </div>
  );
}
