import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";
import { Button, Card, ErrorBox, Input, Select, Spinner } from "../components/ui";
import { api } from "../lib/api";
import { useAuth } from "../lib/auth";
import { formatDateTime } from "../lib/format";
import type { Family, Invitation, User } from "../lib/types";

export function AdminPanel() {
  const { t } = useTranslation();
  const { user: me } = useAuth();
  const qc = useQueryClient();
  const users = useQuery({ queryKey: ["admin", "users"], queryFn: () => api<User[]>("/admin/users") });
  const invitations = useQuery({ queryKey: ["admin", "invitations"], queryFn: () => api<Invitation[]>("/admin/invitations") });
  const families = useQuery({ queryKey: ["admin", "families"], queryFn: () => api<Family[]>("/admin/families") });
  const [email, setEmail] = useState(""); const [role, setRole] = useState("member"); const [fam, setFam] = useState("");
  const [created, setCreated] = useState<string | null>(null); const [famName, setFamName] = useState("");
  const [reset, setReset] = useState<string | null>(null);
  const invite = useMutation({
    mutationFn: () => api<{ token: string }>("/admin/invitations", { body: { email, role, family_id: fam || null } }),
    onSuccess: (r) => { setCreated(`${location.origin}/einladung?token=${r.token}`); setEmail(""); void qc.invalidateQueries({ queryKey: ["admin"] }); },
  });
  const addFamily = useMutation({ mutationFn: () => api("/admin/families", { body: { name: famName } }), onSuccess: () => { setFamName(""); void qc.invalidateQueries({ queryKey: ["admin", "families"] }); } });
  const patch = useMutation({ mutationFn: (v: { id: string; body: object }) => api(`/admin/users/${v.id}`, { method: "PATCH", body: v.body }), onSuccess: () => qc.invalidateQueries({ queryKey: ["admin", "users"] }) });
  const resetPw = useMutation({ mutationFn: (id: string) => api<{ token: string }>(`/admin/users/${id}/password-reset`, { method: "POST" }), onSuccess: (r) => setReset(`${location.origin}/passwort-zuruecksetzen?token=${r.token}`) });
  const delInv = useMutation({ mutationFn: (id: string) => api(`/admin/invitations/${id}`, { method: "DELETE" }), onSuccess: () => qc.invalidateQueries({ queryKey: ["admin", "invitations"] }) });
  const submit = (e: FormEvent) => { e.preventDefault(); invite.mutate(); };

  return (
    <div className="space-y-4">
      <Card className="border-amber-300 text-sm">{t("admin.privacyNote")}</Card>
      <div className="grid gap-4 lg:grid-cols-2">
        <Card><form onSubmit={submit} className="space-y-3">
          <h3 className="font-medium">{t("admin.invite")}</h3>
          <Input label={t("auth.email")} type="email" required value={email} onChange={(e) => setEmail(e.target.value)} />
          <Select label={t("admin.role")} value={role} onChange={(e) => setRole(e.target.value)}>
            <option value="member">{t("admin.member")}</option><option value="admin">{t("admin.admin")}</option></Select>
          <Select label={t("admin.family")} value={fam} onChange={(e) => setFam(e.target.value)}>
            <option value="">–</option>{families.data?.map((f) => <option key={f.id} value={f.id}>{f.name}</option>)}</Select>
          {invite.isError && <ErrorBox error={invite.error} />}
          <Button type="submit" disabled={invite.isPending}>{t("admin.createInvite")}</Button>
          {created && <div role="status" className="space-y-1 text-sm"><p>{t("admin.inviteLink")}</p><code className="block break-all rounded-lg bg-black/5 p-2 dark:bg-white/10">{created}</code></div>}
        </form></Card>
        <Card className="space-y-3">
          <h3 className="font-medium">{t("admin.families")}</h3>
          <ul className="text-sm">{families.data?.map((f) => <li key={f.id}>{f.name}</li>)}</ul>
          <div className="flex gap-2"><div className="flex-1"><Input label={t("admin.familyName")} value={famName} onChange={(e) => setFamName(e.target.value)} /></div>
            <Button className="self-end" onClick={() => famName && addFamily.mutate()}>{t("common.add")}</Button></div>
        </Card>
      </div>
      {reset && <Card role="status" className="space-y-1 text-sm"><p>{t("admin.resetLink")}</p><code className="block break-all rounded-lg bg-black/5 p-2 dark:bg-white/10">{reset}</code></Card>}
      <Card>
        <h3 className="mb-2 font-medium">{t("admin.users")}</h3>
        {users.isPending ? <Spinner /> : users.isError ? <ErrorBox error={users.error} /> : (
          <ul className="divide-y text-sm" style={{ borderColor: "var(--border)" }}>{users.data.map((u) => (
            <li key={u.id} className="flex flex-wrap items-center justify-between gap-2 py-3">
              <div><div className="font-medium">{u.display_name} {u.id === me?.id && <span className="muted">({t("admin.you")})</span>}</div>
                <div className="muted text-xs">{u.email} · {u.role} · {u.is_active ? t("admin.active") : t("admin.inactive")}</div></div>
              {u.id !== me?.id && <div className="flex flex-wrap gap-2">
                <Button variant="secondary" onClick={() => patch.mutate({ id: u.id, body: { is_active: !u.is_active } })}>{u.is_active ? t("admin.deactivate") : t("admin.activate")}</Button>
                <Button variant="secondary" onClick={() => patch.mutate({ id: u.id, body: { role: u.role === "admin" ? "member" : "admin" } })}>{u.role === "admin" ? t("admin.makeMember") : t("admin.makeAdmin")}</Button>
                <Button variant="secondary" onClick={() => resetPw.mutate(u.id)}>{t("admin.resetPassword")}</Button></div>}
            </li>))}</ul>
        )}
      </Card>
      <Card>
        <h3 className="mb-2 font-medium">{t("admin.openInvites")}</h3>
        <ul className="divide-y text-sm" style={{ borderColor: "var(--border)" }}>
          {invitations.data?.filter((i) => !i.accepted_at).map((i) => (
            <li key={i.id} className="flex items-center justify-between gap-2 py-2"><span>{i.email} <span className="muted text-xs">· {t("admin.expires")} {formatDateTime(i.expires_at, me?.timezone)}</span></span>
              <Button variant="ghost" onClick={() => delInv.mutate(i.id)}>{t("common.delete")}</Button></li>))}
        </ul>
      </Card>
    </div>
  );
}
