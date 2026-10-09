import { Plus, Trash2 } from "lucide-react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";
import { Button } from "../ui";
import { api } from "../../lib/api";
import { useAuth } from "../../lib/auth";
import { formatDateTime } from "../../lib/format";
import { aiKeys, type AiConversation } from "./api";

export function ConversationList({ items, activeId, onSelect, onNew }: {
  items: AiConversation[]; activeId: string | null; onSelect: (id: string) => void; onNew: () => void;
}) {
  const { t } = useTranslation();
  const { user } = useAuth();
  const qc = useQueryClient();
  const del = useMutation({
    mutationFn: (id: string) => api(`/ai/conversations/${id}`, { method: "DELETE" }),
    onSuccess: (_r, id) => { if (id === activeId) onNew(); void qc.invalidateQueries({ queryKey: aiKeys.conversations }); },
  });
  return (
    <nav aria-label={t("ai.conversations.title")} className="space-y-2">
      <Button variant="secondary" className="w-full" onClick={onNew}><Plus className="size-4" aria-hidden />{t("ai.conversations.new")}</Button>
      {items.length === 0 && <p className="muted px-1 text-sm">{t("ai.conversations.empty")}</p>}
      <ul className="space-y-1">
        {items.map((c) => (
          <li key={c.id} className="flex items-stretch gap-1">
            <button type="button" aria-current={c.id === activeId ? "true" : undefined} onClick={() => onSelect(c.id)}
              className={`min-h-11 min-w-0 flex-1 rounded-xl px-3 py-1 text-left text-sm hover:bg-black/5 dark:hover:bg-white/10 ${c.id === activeId ? "bg-black/5 font-medium dark:bg-white/10" : ""}`}>
              <span className="block truncate">{c.title || t("ai.conversations.untitled")}</span>
              <span className="muted block text-xs">{formatDateTime(c.updated_at, user?.timezone)}</span>
            </button>
            <button type="button" aria-label={t("ai.conversations.delete", { title: c.title || t("ai.conversations.untitled") })}
              className="inline-flex min-h-11 min-w-11 items-center justify-center rounded-xl hover:bg-black/5 dark:hover:bg-white/10"
              onClick={() => { if (window.confirm(t("ai.conversations.confirmDelete"))) del.mutate(c.id); }}>
              <Trash2 className="size-4" aria-hidden />
            </button>
          </li>
        ))}
      </ul>
    </nav>
  );
}
