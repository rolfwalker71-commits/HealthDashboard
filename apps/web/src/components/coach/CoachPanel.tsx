import { Bot, Plus } from "lucide-react";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router-dom";
import { Chat } from "../ai/Chat";
import { ConsentCard } from "../ai/ConsentCard";
import { useAiStatus } from "../ai/api";
import { assistantState } from "../ai/logic";
import { Empty, ErrorBox, Spinner } from "../ui";
import { useAuth } from "../../lib/auth";
import { useCatalogMap } from "../../lib/queries";
import type { CoachContext } from "../Panels";

const KEY = "hd.coach.conv";
const load = () => { try { return localStorage.getItem(KEY); } catch { return null; } };
const store = (id: string | null) => { try { id ? localStorage.setItem(KEY, id) : localStorage.removeItem(KEY); } catch { /* privater Modus */ } };

/** Inhalt des Coach-Fly-ins: Zustimmung, Startfragen, Gespräch. Kontext sind nur Kennungen, nie Werte. */
export function CoachBody({ context, prompt, nonce }: { context?: CoachContext; prompt?: string; nonce?: number }) {
  const { t } = useTranslation();
  const { user } = useAuth();
  const status = useAiStatus();
  const { name } = useCatalogMap();
  const state = assistantState(status.data);
  const [conv, setConv] = useState<string | null>(load);
  const [chatKey, setChatKey] = useState(0); // nur «Neues Gespräch» setzt den Chat zurück, nicht das Anlegen einer Konversation
  const select = (id: string | null) => { setConv(id); store(id); };
  const fresh = () => { select(null); setChatKey((k) => k + 1); };
  const metricName = context?.metric ? name(context.metric) : null;
  const starters = metricName
    ? [t("coach.starter.metricMeaning", { name: metricName }), t("coach.starter.metricTrend", { name: metricName }), t("coach.starter.metricLinks", { name: metricName })]
    : [t("coach.starter.checkup"), t("coach.starter.form"), t("coach.starter.recovery"), t("coach.starter.week"), t("coach.starter.training")];

  return (
    <div className="flex min-h-full flex-col gap-4">
      {status.isPending && <Spinner />}
      {status.isError && <ErrorBox error={status.error} />}
      {state === "disabled" && (
        <Empty>
          <Bot className="mx-auto mb-2 size-6" aria-hidden />
          <p className="font-semibold">{t("coach.disabled.title")}</p>
          <p className="mx-auto mt-1 max-w-sm">{t("coach.disabled.body")}</p>
          {user?.role === "admin" && <Link className="mt-2 inline-block underline" to="/einstellungen">{t("ai.disabled.adminLink")}</Link>}
        </Empty>
      )}
      {state === "needs_consent" && status.data && <ConsentCard status={status.data} />}
      {state === "ready" && status.data && (
        <>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <p className="muted text-sm">{metricName ? t("coach.context", { name: metricName }) : t("coach.intro")}</p>
            <div className="flex items-center gap-3">
              {conv && <button type="button" onClick={fresh} className="hover-bg inline-flex min-h-9 items-center gap-1 rounded-full px-3 text-sm font-semibold"><Plus className="size-4" aria-hidden />{t("coach.new")}</button>}
              <Link to="/assistent" className="panel-link">{t("coach.allChats")}</Link>
            </div>
          </div>
          <Chat key={chatKey} variant="panel" persona="coach" status={status.data} conversationId={conv} onSelect={select}
            context={context} starters={starters} initialPrompt={prompt && nonce ? { text: prompt, nonce } : null} />
        </>
      )}
    </div>
  );
}
