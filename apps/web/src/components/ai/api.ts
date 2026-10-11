// Typen und Abfragen der KI-Funktionen (Benutzer und Administration).
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../../lib/api";

export interface AiConsent { general: boolean; sensitive: boolean; version: string | null; text_version: string; cloud_voice?: boolean }
export interface AiModelInfo { id: string; name: string; provider_kind: ProviderKind }
/** `voice`: Cloud-Stimme ist eingerichtet (cloud_available) bzw. das Monatslimit ist erreicht; die eigene Wahl steht in `consent.cloud_voice`. */
export interface AiStatus {
  enabled: boolean; consent: AiConsent; models: AiModelInfo[]; default_model_id: string | null;
  voice?: { cloud_available: boolean; limit_reached: boolean };
}
export type ProviderKind = "openai" | "anthropic" | "ollama";
/** Coach = freundliche Persona des Assistenten; der Kontext trägt nur Kennungen (Messgrösse, Gruppe, Bildschirm), nie Werte. */
export type AiPersona = "assistant" | "coach";
export interface AiContext { metric?: string; group?: string; screen?: string }

export interface ToolTraceEntry { name: string; arguments: Record<string, unknown>; ok: boolean; code?: string }
export interface AiMessage { id: string; role: "user" | "assistant"; content: string; tool_calls: ToolTraceEntry[] | null; created_at: string }
export interface AiConversation { id: string; title: string; model_id: string | null; created_at: string; updated_at: string }
export interface AiConversationDetail extends AiConversation { messages: AiMessage[] }
export interface SendResult { user_message: AiMessage; assistant_message: AiMessage; conversation: AiConversation }

export const aiKeys = {
  status: ["ai", "status"] as const,
  conversations: ["ai", "conversations"] as const,
  conversation: (id: string | null) => ["ai", "conversation", id] as const,
};

export const useAiStatus = () => useQuery({ queryKey: aiKeys.status, queryFn: () => api<AiStatus>("/ai/status"), staleTime: 30_000 });
export const useConversations = (enabled: boolean) =>
  useQuery({ queryKey: aiKeys.conversations, queryFn: () => api<AiConversation[]>("/ai/conversations"), enabled });
export const useConversation = (id: string | null) =>
  useQuery({ queryKey: aiKeys.conversation(id), queryFn: () => api<AiConversationDetail>(`/ai/conversations/${id}`), enabled: !!id });

export function useConsentMutations() {
  const qc = useQueryClient();
  const refresh = () => qc.invalidateQueries({ queryKey: ["ai"] });
  const grant = useMutation({
    mutationFn: (v: { sensitive: boolean }) => api<AiConsent>("/ai/consent", { body: { general: true, sensitive: v.sensitive } }),
    onSuccess: refresh,
  });
  const revoke = useMutation({ mutationFn: () => api<AiConsent>("/ai/consent", { method: "DELETE" }), onSuccess: refresh });
  return { grant, revoke };
}

/** Cloud-Stimme für die eigene Person ein- oder ausschalten. */
export function useCloudVoice() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (cloud: boolean) => api<AiConsent>("/ai/voice", { method: "PUT", body: { cloud } }),
    onSuccess: () => qc.invalidateQueries({ queryKey: aiKeys.status }),
  });
}

export function useSendMessage() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (v: { conversationId: string | null; content: string; modelId: string | null; lang: "de" | "en"; persona?: AiPersona; context?: AiContext }) => {
      let id = v.conversationId;
      if (!id) id = (await api<AiConversation>("/ai/conversations", { body: { model_id: v.modelId } })).id;
      const extra = v.persona === "coach" ? { persona: "coach", ...(v.context && Object.keys(v.context).length ? { context: v.context } : {}) } : {};
      const r = await api<SendResult>(`/ai/conversations/${id}/messages`, { body: { content: v.content, model_id: v.modelId, lang: v.lang, ...extra } });
      return { ...r, conversationId: id };
    },
    onSettled: (_r, _e, v) => {
      void qc.invalidateQueries({ queryKey: aiKeys.conversations });
      if (v.conversationId) void qc.invalidateQueries({ queryKey: aiKeys.conversation(v.conversationId) });
    },
  });
}

// ---------- Administration ----------
export interface AdminProvider {
  id: string; kind: ProviderKind; name: string; base_url: string | null; enabled: boolean;
  api_key_set: boolean; api_key_last4: string | null; model_count: number; created_at: string;
}
export interface AdminModel {
  id: string; provider_id: string; provider_name: string; provider_kind: ProviderKind; model_id: string; display_name: string;
  enabled: boolean; price_input_per_mtok: number | null; price_output_per_mtok: number | null;
}
export interface RemoteModel { model_id: string; display_name: string; added: boolean }
export interface TestResult { ok: boolean; model_count?: number; error?: string; message?: string; message_en?: string }
export interface UsageRow {
  key: string; label: string; calls: number; input_tokens: number; output_tokens: number; cost: number;
  calls_without_tokens: number; calls_without_price: number;
}
export interface Usage { group: string; from: string; to: string; rows: UsageRow[]; totals: Omit<UsageRow, "key" | "label"> }
export interface AdminVoice {
  enabled: boolean; available: boolean; api_key_set: boolean; api_key_last4: string | null; monthly_limit: number;
  used_chars: number; used_calls: number; month: string; voice_de: string; voice_en: string;
  default_voice_de: string; default_voice_en: string; limit_reached: boolean;
}
export interface AdminAiSettings { default_model_id: string | null; consent_text_version: string }

export const adminKeys = {
  providers: ["ai", "admin", "providers"] as const,
  models: ["ai", "admin", "models"] as const,
  settings: ["ai", "admin", "settings"] as const,
  voice: ["ai", "admin", "voice"] as const,
};
