import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";
import { Button, Card, Empty, ErrorBox, Input, Segmented, Select, Spinner } from "../components/ui";
import {
  adminKeys, type AdminAiSettings, type AdminModel, type AdminVoice, type AdminProvider, type ProviderKind, type RemoteModel, type TestResult, type Usage,
} from "../components/ai/api";
import { parsePrice } from "../components/ai/logic";
import { currentLang } from "../i18n";
import { api } from "../lib/api";
import { formatDay, formatNumber, isoDay } from "../lib/format";

const KINDS: ProviderKind[] = ["openai", "anthropic", "ollama"];
const URL_HINT: Record<ProviderKind, string> = { openai: "https://api.openai.com", anthropic: "https://api.anthropic.com", ollama: "http://ollama:11434" };

/** Administration → KI: Anbieter, Modelle, Preise, Verbindungstest, Nutzung. Zeigt nie Schlüssel oder Inhalte. */
export function AdminAiPanel() {
  const { t } = useTranslation();
  return (
    <section aria-labelledby="admin-ai-h" className="space-y-4 border-t pt-6" style={{ borderColor: "var(--border)" }}>
      <h2 id="admin-ai-h" className="text-xl font-semibold">{t("ai.admin.title")}</h2>
      <Card className="border-amber-300 text-sm">{t("ai.admin.privacy")}</Card>
      <Providers />
      <Models />
      <VoicePanel />
      <UsagePanel />
    </section>
  );
}

function Providers() {
  const { t } = useTranslation();
  const qc = useQueryClient();
  const list = useQuery({ queryKey: adminKeys.providers, queryFn: () => api<AdminProvider[]>("/admin/ai/providers") });
  const refresh = () => { void qc.invalidateQueries({ queryKey: ["ai"] }); };
  const [kind, setKind] = useState<ProviderKind>("openai");
  const [name, setName] = useState("");
  const [url, setUrl] = useState("");
  const [key, setKey] = useState("");
  const add = useMutation({
    mutationFn: () => api("/admin/ai/providers", { body: { kind, name: name.trim(), base_url: url.trim() || null, api_key: key.trim() || null } }),
    onSuccess: () => { setName(""); setUrl(""); setKey(""); refresh(); },
  });
  const onAdd = (e: FormEvent) => { e.preventDefault(); add.mutate(); };
  return (
    <Card className="space-y-4">
      <h3 className="font-medium">{t("ai.admin.providers")}</h3>
      <p className="muted text-sm">{t("ai.admin.providersHelp")}</p>
      {list.isPending && <Spinner />}
      {list.isError && <ErrorBox error={list.error} />}
      {list.data?.length === 0 && <Empty>{t("ai.admin.noProviders")}</Empty>}
      <ul className="divide-y" style={{ borderColor: "var(--border)" }}>
        {list.data?.map((p) => <ProviderRow key={p.id} p={p} onChange={refresh} />)}
      </ul>
      <form onSubmit={onAdd} className="space-y-3 rounded-md border p-3" style={{ borderColor: "var(--border)" }} aria-label={t("ai.admin.addProvider")}>
        <h4 className="text-sm font-medium">{t("ai.admin.addProvider")}</h4>
        <div className="grid gap-3 sm:grid-cols-2">
          <Select label={t("ai.admin.kind")} value={kind} onChange={(e) => setKind(e.target.value as ProviderKind)}>
            {KINDS.map((k) => <option key={k} value={k}>{t(`ai.provider.${k}`)}</option>)}
          </Select>
          <Input label={t("ai.admin.name")} value={name} onChange={(e) => setName(e.target.value)} required maxLength={120} />
          <Input label={t("ai.admin.baseUrl")} value={url} onChange={(e) => setUrl(e.target.value)} placeholder={URL_HINT[kind]} inputMode="url" autoComplete="off" />
          <Input label={kind === "ollama" ? t("ai.admin.apiKeyOptional") : t("ai.admin.apiKey")} type="password" value={key}
            onChange={(e) => setKey(e.target.value)} autoComplete="off" />
        </div>
        <p className="muted text-xs">{t("ai.admin.keyNote")}</p>
        {add.isError && <ErrorBox error={add.error} />}
        <Button type="submit" disabled={!name.trim() || add.isPending}>{t("ai.admin.addProvider")}</Button>
      </form>
    </Card>
  );
}

function ProviderRow({ p, onChange }: { p: AdminProvider; onChange: () => void }) {
  const { t } = useTranslation();
  const [newKey, setNewKey] = useState("");
  const [result, setResult] = useState<TestResult | null>(null);
  const [remote, setRemote] = useState<RemoteModel[] | null>(null);
  const [picked, setPicked] = useState<string[]>([]);
  const patch = useMutation({ mutationFn: (body: object) => api(`/admin/ai/providers/${p.id}`, { method: "PATCH", body }), onSuccess: () => { setNewKey(""); onChange(); } });
  const del = useMutation({ mutationFn: () => api(`/admin/ai/providers/${p.id}`, { method: "DELETE" }), onSuccess: onChange });
  const test = useMutation({ mutationFn: () => api<TestResult>(`/admin/ai/providers/${p.id}/test`, { method: "POST" }), onSuccess: setResult });
  const load = useMutation({ mutationFn: () => api<RemoteModel[]>(`/admin/ai/providers/${p.id}/remote-models`), onSuccess: (r) => { setRemote(r); setPicked([]); } });
  const imp = useMutation({
    mutationFn: () => api(`/admin/ai/providers/${p.id}/models/import`, { body: { model_ids: picked } }),
    onSuccess: () => { setRemote(null); onChange(); },
  });
  const msg = result && !result.ok ? (currentLang() === "de" ? result.message : result.message_en) : null;
  return (
    <li className="space-y-3 py-3">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <div className="font-medium">{p.name} <span className="muted text-xs">· {t(`ai.provider.${p.kind}`)}</span></div>
          <div className="muted text-xs">
            {p.base_url ?? URL_HINT[p.kind]} · {p.api_key_set ? t("ai.admin.keySet", { last4: p.api_key_last4 ?? "" }) : t("ai.admin.keyNotSet")} ·{" "}
            {t("ai.admin.modelCount", { count: p.model_count })}
          </div>
        </div>
        <label className="flex min-h-11 items-center gap-2 text-sm">
          <input type="checkbox" className="size-5" checked={p.enabled} disabled={patch.isPending}
            onChange={(e) => patch.mutate({ enabled: e.target.checked })} />
          {t("ai.admin.enabled")}<span className="sr-only"> ({p.name})</span>
        </label>
      </div>
      <div className="flex flex-wrap gap-2">
        <Button variant="secondary" disabled={test.isPending} onClick={() => test.mutate()}>{t("ai.admin.test")}<span className="sr-only"> ({p.name})</span></Button>
        <Button variant="secondary" disabled={load.isPending} onClick={() => load.mutate()}>{t("ai.admin.loadModels")}<span className="sr-only"> ({p.name})</span></Button>
        <Button variant="danger" disabled={del.isPending} onClick={() => { if (window.confirm(t("ai.admin.confirmDeleteProvider", { name: p.name }))) del.mutate(); }}>
          {t("common.delete")}<span className="sr-only"> ({p.name})</span>
        </Button>
      </div>
      <div className="flex flex-wrap items-end gap-2">
        <div className="min-w-56 flex-1"><Input label={`${t("ai.admin.replaceKey")} (${p.name})`} type="password" value={newKey} onChange={(e) => setNewKey(e.target.value)} autoComplete="off" id={`key-${p.id}`} /></div>
        <Button variant="secondary" disabled={!newKey.trim() || patch.isPending} onClick={() => patch.mutate({ api_key: newKey.trim() })}>{t("common.save")}</Button>
        {p.api_key_set && <Button variant="ghost" disabled={patch.isPending} onClick={() => patch.mutate({ api_key: "" })}>{t("ai.admin.removeKey")}</Button>}
      </div>
      {test.isPending && <Spinner label={t("ai.admin.testing")} />}
      {result && (
        <div role="status" className={`rounded-md border p-3 text-sm ${result.ok ? "border-emerald-300 bg-emerald-50 text-emerald-900 dark:border-emerald-800 dark:bg-emerald-950 dark:text-emerald-100" : "border-red-300 bg-red-50 text-red-800 dark:border-red-900 dark:bg-red-950 dark:text-red-200"}`}>
          {result.ok ? t("ai.admin.testOk", { count: result.model_count ?? 0 }) : (msg ?? t("ai.admin.testFailed"))}
        </div>
      )}
      {(patch.isError || del.isError || test.isError || load.isError || imp.isError) && <ErrorBox error={patch.error ?? del.error ?? test.error ?? load.error ?? imp.error} />}
      {remote && (
        <fieldset className="space-y-2 rounded-md border p-3" style={{ borderColor: "var(--border)" }}>
          <legend className="px-1 text-sm font-medium">{t("ai.admin.remoteModels", { count: remote.length })}</legend>
          {remote.length === 0 && <p className="muted text-sm">{t("ai.admin.noRemoteModels")}</p>}
          <ul className="max-h-60 space-y-1 overflow-y-auto">
            {remote.map((m) => (
              <li key={m.model_id}>
                <label className="flex min-h-9 items-center gap-2 text-sm">
                  <input type="checkbox" className="size-4" disabled={m.added} checked={m.added || picked.includes(m.model_id)}
                    onChange={(e) => setPicked(e.target.checked ? [...picked, m.model_id] : picked.filter((x) => x !== m.model_id))} />
                  <span className="break-all">{m.display_name}</span>{m.added && <span className="muted text-xs">({t("ai.admin.alreadyAdded")})</span>}
                </label>
              </li>
            ))}
          </ul>
          <div className="flex gap-2">
            <Button disabled={!picked.length || imp.isPending} onClick={() => imp.mutate()}>{t("ai.admin.addSelected", { count: picked.length })}</Button>
            <Button variant="ghost" onClick={() => setRemote(null)}>{t("common.close")}</Button>
          </div>
        </fieldset>
      )}
    </li>
  );
}

function Models() {
  const { t } = useTranslation();
  const qc = useQueryClient();
  const models = useQuery({ queryKey: adminKeys.models, queryFn: () => api<AdminModel[]>("/admin/ai/models") });
  const providers = useQuery({ queryKey: adminKeys.providers, queryFn: () => api<AdminProvider[]>("/admin/ai/providers") });
  const settings = useQuery({ queryKey: adminKeys.settings, queryFn: () => api<AdminAiSettings>("/admin/ai/settings") });
  const refresh = () => { void qc.invalidateQueries({ queryKey: ["ai"] }); };
  const [pid, setPid] = useState("");
  const [mid, setMid] = useState("");
  const add = useMutation({
    mutationFn: () => api("/admin/ai/models", { body: { provider_id: pid || providers.data?.[0]?.id, model_id: mid.trim() } }),
    onSuccess: () => { setMid(""); refresh(); },
  });
  const setDefault = useMutation({
    mutationFn: (id: string) => api("/admin/ai/settings", { method: "PATCH", body: { default_model_id: id } }), onSuccess: refresh,
  });
  return (
    <Card className="space-y-4">
      <h3 className="font-medium">{t("ai.admin.models")}</h3>
      <p className="muted text-sm">{t("ai.admin.modelsHelp")}</p>
      {models.isPending && <Spinner />}
      {models.isError && <ErrorBox error={models.error} />}
      {models.data?.length === 0 && <Empty>{t("ai.admin.noModels")}</Empty>}
      <ul className="divide-y" style={{ borderColor: "var(--border)" }}>
        {models.data?.map((m) => (
          <ModelRow key={m.id} m={m} isDefault={settings.data?.default_model_id === m.id} onDefault={() => setDefault.mutate(m.id)} onChange={refresh} />
        ))}
      </ul>
      {setDefault.isError && <ErrorBox error={setDefault.error} />}
      {!!providers.data?.length && (
        <form onSubmit={(e) => { e.preventDefault(); add.mutate(); }} className="flex flex-wrap items-end gap-2" aria-label={t("ai.admin.addModel")}>
          <div className="min-w-40"><Select label={t("ai.admin.provider")} value={pid || providers.data[0].id} onChange={(e) => setPid(e.target.value)}>
            {providers.data.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
          </Select></div>
          <div className="min-w-56 flex-1"><Input label={t("ai.admin.modelId")} value={mid} onChange={(e) => setMid(e.target.value)} maxLength={200} autoComplete="off" /></div>
          <Button type="submit" disabled={!mid.trim() || add.isPending}>{t("ai.admin.addModel")}</Button>
        </form>
      )}
      {add.isError && <ErrorBox error={add.error} />}
    </Card>
  );
}

function ModelRow({ m, isDefault, onDefault, onChange }: { m: AdminModel; isDefault: boolean; onDefault: () => void; onChange: () => void }) {
  const { t } = useTranslation();
  const [pin, setPin] = useState(m.price_input_per_mtok === null ? "" : String(m.price_input_per_mtok));
  const [pout, setPout] = useState(m.price_output_per_mtok === null ? "" : String(m.price_output_per_mtok));
  const patch = useMutation({ mutationFn: (body: object) => api(`/admin/ai/models/${m.id}`, { method: "PATCH", body }), onSuccess: onChange });
  const del = useMutation({ mutationFn: () => api(`/admin/ai/models/${m.id}`, { method: "DELETE" }), onSuccess: onChange });
  const a = parsePrice(pin), b = parsePrice(pout);
  const invalid = Number.isNaN(a) || Number.isNaN(b);
  return (
    <li className="space-y-2 py-3">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <div className="font-medium">{m.display_name} {isDefault && <span className="rounded-full bg-brand-100 px-2 py-0.5 text-xs text-brand-800">{t("ai.admin.default")}</span>}</div>
          <div className="muted break-all text-xs">{m.provider_name} · {m.model_id}</div>
        </div>
        <label className="flex min-h-11 items-center gap-2 text-sm">
          <input type="checkbox" className="size-5" checked={m.enabled} disabled={patch.isPending} onChange={(e) => patch.mutate({ enabled: e.target.checked })} />
          {t("ai.admin.enabled")}<span className="sr-only"> ({m.display_name})</span>
        </label>
      </div>
      <div className="flex flex-wrap items-end gap-2">
        <div className="w-40"><Input label={`${t("ai.admin.priceIn")} (${m.display_name})`} value={pin} onChange={(e) => setPin(e.target.value)} inputMode="decimal" /></div>
        <div className="w-40"><Input label={`${t("ai.admin.priceOut")} (${m.display_name})`} value={pout} onChange={(e) => setPout(e.target.value)} inputMode="decimal" /></div>
        <Button variant="secondary" disabled={invalid || patch.isPending}
          onClick={() => patch.mutate({ price_input_per_mtok: a, price_output_per_mtok: b })}>{t("ai.admin.savePrices")}<span className="sr-only"> ({m.display_name})</span></Button>
        {!isDefault && m.enabled && <Button variant="ghost" onClick={onDefault}>{t("ai.admin.makeDefault")}<span className="sr-only"> ({m.display_name})</span></Button>}
        <Button variant="danger" disabled={del.isPending} onClick={() => { if (window.confirm(t("ai.admin.confirmDeleteModel", { name: m.display_name }))) del.mutate(); }}>
          {t("common.delete")}<span className="sr-only"> ({m.display_name})</span>
        </Button>
      </div>
      {invalid && <p role="alert" className="text-xs text-red-700 dark:text-red-300">{t("ai.admin.priceInvalid")}</p>}
      {(patch.isError || del.isError) && <ErrorBox error={patch.error ?? del.error} />}
    </li>
  );
}

function VoicePanel() {
  const { t } = useTranslation();
  const qc = useQueryClient();
  const q = useQuery({ queryKey: adminKeys.voice, queryFn: () => api<AdminVoice>("/admin/ai/voice") });
  const [key, setKey] = useState("");
  const [limit, setLimit] = useState<string | null>(null);
  const [de, setDe] = useState<string | null>(null);
  const [en, setEn] = useState<string | null>(null);
  const done = (v: AdminVoice) => { qc.setQueryData(adminKeys.voice, v); void qc.invalidateQueries({ queryKey: ["ai", "status"] }); setKey(""); setLimit(null); setDe(null); setEn(null); };
  const save = useMutation({ mutationFn: (body: Record<string, unknown>) => api<AdminVoice>("/admin/ai/voice", { method: "PUT", body }), onSuccess: done });
  const test = useMutation({
    mutationFn: () => api<{ ok: boolean; message?: string; message_en?: string }>("/admin/ai/voice/test", { method: "POST" }),
    onSuccess: () => { void qc.invalidateQueries({ queryKey: adminKeys.voice }); },
  });
  if (q.isPending) return <Card><Spinner /></Card>;
  if (q.isError) return <Card><ErrorBox error={q.error} /></Card>;
  const v = q.data;
  const limitValue = limit ?? String(v.monthly_limit);
  const parsed = Number(limitValue.replace(/[’'\s]/g, ""));
  const limitOk = limitValue.trim() !== "" && Number.isInteger(parsed) && parsed >= 0;
  const dirty = key.trim() !== "" || limit !== null || de !== null || en !== null;
  const submit = (e: FormEvent) => {
    e.preventDefault();
    save.mutate({
      ...(key.trim() ? { api_key: key.trim() } : {}), ...(limit !== null && limitOk ? { monthly_limit: parsed } : {}),
      ...(de !== null && de.trim() ? { voice_de: de.trim() } : {}), ...(en !== null && en.trim() ? { voice_en: en.trim() } : {}),
    });
  };
  const failure = test.data && !test.data.ok ? ((currentLang() === "de" ? test.data.message : test.data.message_en) ?? t("ai.admin.voice.testFailed")) : null;
  return (
    <Card className="space-y-4" aria-labelledby="admin-voice-h">
      <h3 id="admin-voice-h" className="font-medium">{t("ai.admin.voice.title")}</h3>
      <p className="muted text-sm">{t("ai.admin.voice.help")}</p>
      <label className="flex min-h-11 items-center gap-3 text-sm">
        <input type="checkbox" className="size-5" checked={v.enabled} disabled={save.isPending || !v.api_key_set}
          onChange={(e) => save.mutate({ enabled: e.target.checked })} />
        <span className="font-medium">{t("ai.admin.voice.enabled")}</span>
      </label>
      <form onSubmit={submit} className="space-y-3" aria-label={t("ai.admin.voice.title")}>
        <div className="grid gap-3 sm:grid-cols-2">
          <Input label={t("ai.admin.voice.apiKey")} type="password" value={key} onChange={(e) => setKey(e.target.value)} autoComplete="off"
            placeholder={v.api_key_set ? t("ai.admin.voice.keySet", { last4: v.api_key_last4 ?? "" }) : ""} />
          <Input label={t("ai.admin.voice.limit")} inputMode="numeric" value={limitValue} onChange={(e) => setLimit(e.target.value)} aria-invalid={!limitOk} />
          <Input label={t("ai.admin.voice.voiceDe")} value={de ?? v.voice_de} onChange={(e) => setDe(e.target.value)} autoComplete="off" />
          <Input label={t("ai.admin.voice.voiceEn")} value={en ?? v.voice_en} onChange={(e) => setEn(e.target.value)} autoComplete="off" />
        </div>
        <p className="muted text-xs">{t("ai.admin.voice.note")}</p>
        <div className="flex flex-wrap gap-2">
          <Button type="submit" disabled={!dirty || !limitOk || save.isPending}>{t("ai.admin.voice.save")}</Button>
          <Button type="button" variant="secondary" disabled={!v.api_key_set || test.isPending} onClick={() => test.mutate()}>{t("ai.admin.voice.test")}</Button>
          {v.api_key_set && (
            <Button type="button" variant="danger" disabled={save.isPending}
              onClick={() => { if (window.confirm(t("ai.admin.voice.confirmClear"))) save.mutate({ clear_api_key: true, enabled: false }); }}>
              {t("ai.admin.voice.clear")}
            </Button>
          )}
        </div>
      </form>
      {test.data && (
        <p role="status" className="text-sm" style={{ color: test.data.ok ? "var(--ok)" : "var(--bad)" }}>
          {test.data.ok ? t("ai.admin.voice.testOk") : failure}
        </p>
      )}
      {(save.isError || test.isError) && <ErrorBox error={save.error ?? test.error} />}
      <p className="text-sm tabular-nums">
        {t("ai.admin.voice.usage", { used: formatNumber(v.used_chars, 0), limit: v.monthly_limit > 0 ? formatNumber(v.monthly_limit, 0) : "∞", calls: formatNumber(v.used_calls, 0), month: v.month })}
        {v.limit_reached && <strong className="ml-2" style={{ color: "var(--warn)" }}>{t("ai.admin.voice.limitReached")}</strong>}
      </p>
    </Card>
  );
}

function UsagePanel() {
  const { t } = useTranslation();
  const today = new Date();
  const start = new Date(today);
  start.setDate(start.getDate() - 29);
  const [group, setGroup] = useState<"day" | "user" | "model">("day");
  const [from, setFrom] = useState(isoDay(start));
  const [to, setTo] = useState(isoDay(today));
  const q = useQuery({
    queryKey: ["ai", "admin", "usage", group, from, to],
    queryFn: () => api<Usage>(`/admin/ai/usage?group=${group}&from=${from}&to=${to}`),
  });
  const n = (v: number) => formatNumber(v, 0);
  return (
    <Card className="space-y-4">
      <h3 className="font-medium">{t("ai.admin.usage")}</h3>
      <p className="muted text-sm">{t("ai.admin.usageHelp")}</p>
      <div className="flex flex-wrap items-end gap-3">
        <Segmented label={t("ai.admin.groupBy")} value={group} onChange={setGroup}
          options={(["day", "user", "model"] as const).map((g) => ({ value: g, label: t(`ai.admin.group.${g}`) }))} />
        <div className="w-40"><Input label={t("ai.admin.from")} type="date" value={from} onChange={(e) => setFrom(e.target.value)} /></div>
        <div className="w-40"><Input label={t("ai.admin.to")} type="date" value={to} onChange={(e) => setTo(e.target.value)} /></div>
      </div>
      {q.isPending && <Spinner />}
      {q.isError && <ErrorBox error={q.error} />}
      {q.data && q.data.rows.length === 0 && <Empty>{t("ai.admin.noUsage")}</Empty>}
      {q.data && q.data.rows.length > 0 && (
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <caption className="sr-only">{t("ai.admin.usage")}</caption>
            <thead><tr className="muted text-left text-xs">
              <th scope="col" className="py-1 pr-3">{t(`ai.admin.group.${group}`)}</th>
              <th scope="col" className="px-2 text-right">{t("ai.admin.calls")}</th>
              <th scope="col" className="px-2 text-right">{t("ai.admin.tokensIn")}</th>
              <th scope="col" className="px-2 text-right">{t("ai.admin.tokensOut")}</th>
              <th scope="col" className="pl-2 text-right">{t("ai.admin.cost")}</th>
            </tr></thead>
            <tbody>
              {q.data.rows.map((r) => (
                <tr key={r.key} className="border-t" style={{ borderColor: "var(--border)" }}>
                  <th scope="row" className="py-1.5 pr-3 text-left font-normal">{group === "day" ? formatDay(r.label) : r.label}</th>
                  <td className="px-2 text-right tabular-nums">{n(r.calls)}</td>
                  <td className="px-2 text-right tabular-nums">{n(r.input_tokens)}</td>
                  <td className="px-2 text-right tabular-nums">{n(r.output_tokens)}</td>
                  <td className="pl-2 text-right tabular-nums">{formatNumber(r.cost, 4)}</td>
                </tr>
              ))}
            </tbody>
            <tfoot><tr className="border-t font-medium" style={{ borderColor: "var(--border)" }}>
              <th scope="row" className="py-1.5 pr-3 text-left">{t("ai.admin.total")}</th>
              <td className="px-2 text-right tabular-nums">{n(q.data.totals.calls)}</td>
              <td className="px-2 text-right tabular-nums">{n(q.data.totals.input_tokens)}</td>
              <td className="px-2 text-right tabular-nums">{n(q.data.totals.output_tokens)}</td>
              <td className="pl-2 text-right tabular-nums">{formatNumber(q.data.totals.cost, 4)}</td>
            </tr></tfoot>
          </table>
          {(q.data.totals.calls_without_price > 0 || q.data.totals.calls_without_tokens > 0) && (
            <p className="muted mt-2 text-xs">{t("ai.admin.unpriced", { price: q.data.totals.calls_without_price, tokens: q.data.totals.calls_without_tokens })}</p>
          )}
          <p className="muted mt-2 text-xs">{t("ai.admin.costNote")}</p>
        </div>
      )}
    </Card>
  );
}
