import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";
import { Button, Card, Empty, ErrorBox, Input, PageHeader, Segmented, Select, Spinner } from "../components/ui";
import { api } from "../lib/api";
import { useAuth } from "../lib/auth";
import { formatDateTime, formatNumber } from "../lib/format";
import { isOfflineEnabled, setOfflineEnabled } from "../lib/offline";
import { applyTheme, getTheme, type Theme } from "../lib/theme";
import { useCatalogMap } from "../lib/queries";
import { OriginBadge } from "../components/OriginBadge";
import { originOfPlatform } from "../lib/origin";
import type { Device, SessionInfo, SyncStatus } from "../lib/types";
import { setLanguage } from "../i18n";
import { AdminPanel } from "./AdminPage";
import { NotificationSettings } from "../components/notifications/NotificationSettings";
import { AdminAiPanel } from "./AdminAiPanel";
import { AiSettingsTab } from "../components/ai/AiSettingsTab";
import { SharingPanel } from "./SharingPanel";

type Tab = "profile" | "devices" | "sync" | "security" | "privacy" | "sharing" | "notifications" | "ai" | "admin";

export function SettingsPage() {
  const { t } = useTranslation();
  const { user, logout } = useAuth();
  const [tab, setTab] = useState<Tab>("profile");
  const tabs: Tab[] = ["profile", "devices", "sync", "security", "privacy", "sharing", "notifications", "ai", ...(user?.role === "admin" ? (["admin"] as Tab[]) : [])];
  return (
    <div className="space-y-4">
      <PageHeader title={t("nav.settings")} actions={<Button variant="secondary" onClick={() => void logout()}>{t("auth.logout")}</Button>} />
      <div className="-mx-1 max-w-full overflow-x-auto px-1 pb-1">
        <Segmented label={t("nav.settings")} value={tab} onChange={setTab} options={tabs.map((x) => ({ value: x, label: t(`settings.tab.${x}`) }))} />
      </div>
      {tab === "profile" && <Profile />}
      {tab === "devices" && <Devices />}
      {tab === "sync" && <Sync />}
      {tab === "security" && <Security />}
      {tab === "privacy" && <Privacy />}
      {tab === "notifications" && <NotificationSettings />}
      {tab === "sharing" && <SharingPanel />}
      {tab === "ai" && <AiSettingsTab />}
      {tab === "admin" && <div className="space-y-6"><AdminPanel /><AdminAiPanel /></div>}
      <p className="muted text-xs" data-testid="app-build">{t("settings.build", { at: formatDateTime(__APP_BUILD__, user?.timezone) })}</p>
    </div>
  );
}

function Profile() {
  const { t, i18n } = useTranslation();
  const { user, reload } = useAuth();
  const [name, setName] = useState(user?.display_name ?? "");
  const [tz, setTz] = useState(user?.timezone ?? "Europe/Zurich");
  const [theme, setTheme] = useState<Theme>(getTheme());
  const save = useMutation({ mutationFn: () => api("/me", { method: "PATCH", body: { display_name: name, timezone: tz } }), onSuccess: () => reload() });
  const lang = (() => { try { return localStorage.getItem("hd.lang") ?? "system"; } catch { return "system"; } })();
  const [langSel, setLangSel] = useState(lang);
  const zones = (Intl as unknown as { supportedValuesOf?: (k: string) => string[] }).supportedValuesOf?.("timeZone") ?? ["Europe/Zurich", "UTC"];
  return (
    <Card className="max-w-xl space-y-4">
      <p className="muted text-sm">{user?.email}</p>
      <Input label={t("auth.displayName")} value={name} onChange={(e) => setName(e.target.value)} />
      <Select label={t("settings.language")} value={langSel} onChange={(e) => { setLangSel(e.target.value); setLanguage(e.target.value as "de" | "en" | "system"); void api("/me", { method: "PATCH", body: { locale: e.target.value === "en" ? "en" : "de-CH" } }); }}>
        <option value="system">{t("settings.system")}</option><option value="de">Deutsch (Schweiz)</option><option value="en">English</option>
      </Select>
      <Select label={t("settings.timezone")} value={tz} onChange={(e) => setTz(e.target.value)}>
        {zones.map((z) => <option key={z} value={z}>{z}</option>)}
      </Select>
      <div className="space-y-1"><span className="muted text-sm">{t("settings.theme")}</span>
        <div><Segmented label={t("settings.theme")} value={theme} onChange={(v) => { setTheme(v); applyTheme(v); }}
          options={[{ value: "system", label: t("settings.system") }, { value: "light", label: t("settings.light") }, { value: "dark", label: t("settings.dark") }]} /></div></div>
      <p className="muted text-xs">{t("settings.formats", { lang: i18n.language })}</p>
      {save.isError && <ErrorBox error={save.error} />}
      <Button onClick={() => save.mutate()} disabled={save.isPending}>{t("common.save")}</Button>
    </Card>
  );
}

const originList = (platform: string | undefined) => { const o = originOfPlatform(platform ?? ""); return o ? [o] : []; };

function Devices() {
  const { t } = useTranslation();
  const { user } = useAuth();
  const qc = useQueryClient();
  const devices = useQuery({ queryKey: ["devices"], queryFn: () => api<Device[]>("/me/devices") });
  const revoke = useMutation({ mutationFn: (id: string) => api(`/me/devices/${id}`, { method: "DELETE" }), onSuccess: () => qc.invalidateQueries({ queryKey: ["devices"] }) });
  if (devices.isPending) return <Spinner />;
  if (devices.isError) return <ErrorBox error={devices.error} />;
  const list = devices.data.filter((d) => !d.revoked_at);
  return (
    <div className="space-y-3">
      <p className="muted text-sm">{t("settings.devicesHelp")}</p>
      {list.length === 0 ? <Empty>{t("settings.noDevices")}</Empty> : list.map((d) => (
        <Card key={d.id} className="flex flex-wrap items-center justify-between gap-3">
          <div><div className="flex items-center gap-2 font-medium">{d.name}<OriginBadge origins={originList(d.platform)} full /></div>
            <div className="muted text-xs">{[d.platform, d.model, d.app_version && `v${d.app_version}`].filter(Boolean).join(" · ")}</div>
            <div className="muted text-xs">{t("settings.lastSeen")}: {d.last_seen_at ? formatDateTime(d.last_seen_at, user?.timezone) : "–"}</div></div>
          <Button variant="danger" onClick={() => { if (confirm(t("settings.confirmRevoke", { name: d.name }))) revoke.mutate(d.id); }}>{t("settings.revoke")}</Button>
        </Card>
      ))}
    </div>
  );
}

function Sync() {
  const { t } = useTranslation();
  const { user } = useAuth();
  const { name } = useCatalogMap();
  const q = useQuery({ queryKey: ["sync", "status"], queryFn: () => api<SyncStatus>("/sync/status"), refetchInterval: 30_000 });
  if (q.isPending) return <Spinner />;
  if (q.isError) return <ErrorBox error={q.error} />;
  const s = q.data;
  return (
    <div className="space-y-4">
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
        <Card className="panel-tone"><div className="muted text-xs">{t("sync.total")}</div><div className="stat-value text-4xl text-[var(--tone,var(--accent))]">{formatNumber(s.total_samples, 0)}</div></Card>
        <Card className="panel-tone"><div className="muted text-xs">{t("sync.types")}</div><div className="stat-value text-4xl text-[var(--tone,var(--accent))]">{s.types_with_data}</div></Card>
        <Card className="col-span-2 sm:col-span-1"><div className="muted text-xs">{t("sync.last")}</div><div className="text-lg font-semibold">{s.last_synced_at ? formatDateTime(s.last_synced_at, user?.timezone) : "–"}</div></Card>
      </div>
      {s.last_error && <Card className="border-red-300"><div className="text-sm font-medium text-red-700 dark:text-red-300">{t("sync.lastError")}</div>
        <div className="text-sm">{s.last_error.message}</div><div className="muted text-xs">{formatDateTime(s.last_error.occurred_at, user?.timezone)}</div></Card>}
      <Card>
        <h3 className="mb-2 font-medium">{t("sync.devices")}</h3>
        {s.devices.length === 0 ? <p className="muted text-sm">{t("settings.noDevices")}</p> : (
          <ul className="space-y-1 text-sm">{s.devices.map((d) => (
            <li key={d.device_id} className="flex justify-between gap-2"><span>{d.name}</span>
              <span className="muted">{d.last_synced_at ? formatDateTime(d.last_synced_at, user?.timezone) : "–"} · {formatNumber(d.sample_count, 0)}</span></li>))}</ul>
        )}
      </Card>
      <Card>
        <h3 className="mb-2 font-medium">{t("sync.perType")}</h3>
        <ul className="divide-y text-sm" style={{ borderColor: "var(--border)" }}>
          {s.states.sort((a, b) => b.sample_count - a.sample_count).map((st) => (
            <li key={st.data_type} className="flex flex-wrap justify-between gap-2 py-2">
              <span>{name(st.data_type)}</span>
              <span className="muted">{formatNumber(st.sample_count, 0)} · {st.history_complete ? t("sync.complete") : t("sync.importing")}</span>
            </li>))}
        </ul>
      </Card>
    </div>
  );
}

function Security() {
  const { t } = useTranslation();
  const { user } = useAuth();
  const qc = useQueryClient();
  const [cur, setCur] = useState(""); const [next, setNext] = useState(""); const [done, setDone] = useState(false);
  const change = useMutation({ mutationFn: () => api("/auth/change-password", { body: { current_password: cur, new_password: next } }), onSuccess: () => setDone(true) });
  const sessions = useQuery({ queryKey: ["sessions"], queryFn: () => api<SessionInfo[]>("/me/sessions") });
  const revoke = useMutation({ mutationFn: (id: string) => api(`/me/sessions/${id}`, { method: "DELETE" }), onSuccess: () => qc.invalidateQueries({ queryKey: ["sessions"] }) });
  const submit = (e: FormEvent) => { e.preventDefault(); change.mutate(); };
  return (
    <div className="grid gap-4 lg:grid-cols-2">
      <Card><form onSubmit={submit} className="space-y-3">
        <h3 className="font-medium">{t("settings.changePassword")}</h3>
        <Input label={t("settings.currentPassword")} type="password" autoComplete="current-password" required value={cur} onChange={(e) => setCur(e.target.value)} />
        <Input label={t("auth.newPassword")} type="password" autoComplete="new-password" required minLength={12} value={next} onChange={(e) => setNext(e.target.value)} />
        {change.isError && <ErrorBox error={change.error} />}
        {done && <p role="status" className="text-sm text-green-700 dark:text-green-300">{t("settings.passwordChanged")}</p>}
        <Button type="submit" disabled={change.isPending}>{t("common.save")}</Button>
      </form></Card>
      <Card>
        <h3 className="mb-2 font-medium">{t("settings.sessions")}</h3>
        {sessions.isPending ? <Spinner /> : sessions.isError ? <ErrorBox error={sessions.error} /> : (
          <ul className="space-y-2 text-sm">{sessions.data.map((s) => (
            <li key={s.chain_id} className="flex items-center justify-between gap-2">
              <div className="min-w-0"><div className="truncate">{s.user_agent ?? "–"}</div><div className="muted text-xs">{formatDateTime(s.created_at, user?.timezone)}</div></div>
              <Button variant="secondary" onClick={() => revoke.mutate(s.chain_id)}>{t("settings.endSession")}</Button>
            </li>))}</ul>
        )}
      </Card>
    </div>
  );
}

function Privacy() {
  const { t } = useTranslation();
  const [offline, setOffline] = useState(isOfflineEnabled());
  return (
    <Card className="max-w-xl space-y-3">
      <h3 className="font-medium">{t("settings.offlineTitle")}</h3>
      <p className="muted text-sm">{t("settings.offlineHelp")}</p>
      <label className="flex min-h-11 items-center gap-3"><input type="checkbox" className="size-5" checked={offline}
        onChange={(e) => { setOffline(e.target.checked); setOfflineEnabled(e.target.checked); }} />{t("settings.offlineToggle")}</label>
      <p className="muted text-xs">{t("settings.privacyNote")}</p>
    </Card>
  );
}
