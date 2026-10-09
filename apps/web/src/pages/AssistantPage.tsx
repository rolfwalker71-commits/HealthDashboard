import { Bot, Menu } from "lucide-react";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router-dom";
import { Button, Card, Empty, ErrorBox, PageHeader, Spinner } from "../components/ui";
import { useAiStatus, useConversations } from "../components/ai/api";
import { Chat } from "../components/ai/Chat";
import { ConsentCard } from "../components/ai/ConsentCard";
import { ConversationList } from "../components/ai/ConversationList";
import { assistantState } from "../components/ai/logic";
import { useAuth } from "../lib/auth";

export function AssistantPage() {
  const { t } = useTranslation();
  const { user } = useAuth();
  const status = useAiStatus();
  const state = assistantState(status.data);
  const conversations = useConversations(state === "ready");
  const [active, setActive] = useState<string | null>(null);
  const [showList, setShowList] = useState(false);

  return (
    <div>
      <PageHeader title={t("nav.assistant")} />
      {status.isPending && <Spinner />}
      {status.isError && <ErrorBox error={status.error} />}
      {state === "disabled" && (
        <Empty>
          <Bot className="mx-auto mb-2 size-6" aria-hidden />
          <p className="font-medium">{t("ai.disabled.title")}</p>
          <p className="mx-auto mt-1 max-w-md">{t("ai.disabled.body")}</p>
          {user?.role === "admin" && <Link className="mt-2 inline-block underline" to="/einstellungen">{t("ai.disabled.adminLink")}</Link>}
        </Empty>
      )}
      {state === "needs_consent" && status.data && <ConsentCard status={status.data} />}
      {state === "ready" && status.data && (
        <div className="grid gap-4 lg:grid-cols-[17rem_1fr]">
          <div className="lg:hidden">
            <Button variant="secondary" aria-expanded={showList} aria-controls="ai-conversations" onClick={() => setShowList((v) => !v)}>
              <Menu className="size-4" aria-hidden />{t("ai.conversations.title")} ({conversations.data?.length ?? 0})
            </Button>
          </div>
          <aside id="ai-conversations" className={`${showList ? "block" : "hidden"} lg:block`}>
            <Card className="p-3">
              <ConversationList items={conversations.data ?? []} activeId={active}
                onSelect={(id) => { setActive(id); setShowList(false); }} onNew={() => { setActive(null); setShowList(false); }} />
            </Card>
          </aside>
          <section aria-label={t("nav.assistant")}><Chat key={active ?? "new"} status={status.data} conversationId={active} onSelect={setActive} /></section>
        </div>
      )}
    </div>
  );
}
