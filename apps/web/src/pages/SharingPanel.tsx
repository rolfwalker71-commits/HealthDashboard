import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Lock } from "lucide-react";
import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { useNavigate } from "react-router-dom";
import { Button, Card, Empty, ErrorBox, Spinner } from "../components/ui";
import { api, setViewAs } from "../lib/api";

interface Person { id: string; display_name: string }
interface Category { id: string; sensitive: boolean }
interface Grant { grantee: Person; categories: string[] }
interface Shared { owner: Person; categories: string[] }

export function SharingPanel() {
  const { t } = useTranslation();
  const nav = useNavigate();
  const qc = useQueryClient();
  const members = useQuery({ queryKey: ["sharing", "members"], queryFn: () => api<Person[]>("/sharing/family-members") });
  const cats = useQuery({ queryKey: ["sharing", "categories"], queryFn: () => api<Category[]>("/sharing/categories"), staleTime: Infinity });
  const grants = useQuery({ queryKey: ["sharing", "grants"], queryFn: () => api<Grant[]>("/sharing/grants") });
  const withMe = useQuery({ queryKey: ["sharing", "with-me"], queryFn: () => api<Shared[]>("/sharing/shared-with-me") });
  const label = (id: string) => (id === "gps" ? t("sharing.gps") : t(`group.${id}`));
  const open = (id: string) => { setViewAs(id); qc.removeQueries({ predicate: (q) => !["catalog", "config", "dashboards", "devices", "sessions", "admin", "sync", "sharing"].includes(String(q.queryKey[0])) }); void qc.invalidateQueries(); nav("/"); };

  if (members.isPending || cats.isPending || grants.isPending) return <Spinner />;
  if (members.isError) return <ErrorBox error={members.error} />;
  return (
    <div className="space-y-4">
      <Card className="flex items-start gap-3 text-sm"><Lock className="mt-0.5 size-5 shrink-0 text-brand-600" aria-hidden /><p>{t("sharing.intro")}</p></Card>
      <section aria-labelledby="share-mine" className="space-y-3">
        <h2 id="share-mine" className="font-medium">{t("sharing.mine")}</h2>
        {members.data.length === 0 ? <Empty>{t("sharing.noFamily")}</Empty> : members.data.map((m) => (
          <PersonGrant key={m.id} person={m} categories={cats.data ?? []} current={grants.data?.find((g) => g.grantee.id === m.id)?.categories ?? []} label={label} />
        ))}
      </section>
      <section aria-labelledby="share-with-me" className="space-y-3">
        <h2 id="share-with-me" className="font-medium">{t("sharing.withMe")}</h2>
        {withMe.data?.length ? withMe.data.map((s) => (
          <Card key={s.owner.id} className="flex flex-wrap items-center justify-between gap-3">
            <div><div className="font-medium">{s.owner.display_name}</div><div className="muted text-xs">{s.categories.map(label).join(", ")}</div></div>
            <Button variant="secondary" onClick={() => open(s.owner.id)}>{t("sharing.view")}</Button>
          </Card>)) : <Empty>{t("sharing.nobody")}</Empty>}
      </section>
    </div>
  );
}

function PersonGrant({ person, categories, current, label }: { person: Person; categories: Category[]; current: string[]; label: (id: string) => string }) {
  const { t } = useTranslation();
  const qc = useQueryClient();
  const [sel, setSel] = useState<string[]>(current);
  useEffect(() => setSel(current), [current.join(",")]); // eslint-disable-line react-hooks/exhaustive-deps
  const save = useMutation({ mutationFn: () => api(`/sharing/grants/${person.id}`, { method: "PUT", body: { categories: sel } }), onSuccess: () => qc.invalidateQueries({ queryKey: ["sharing"] }) });
  const revoke = useMutation({ mutationFn: () => api(`/sharing/grants/${person.id}`, { method: "DELETE" }), onSuccess: () => qc.invalidateQueries({ queryKey: ["sharing"] }) });
  const toggle = (id: string) => setSel((s) => (s.includes(id) ? s.filter((x) => x !== id) : [...s, id]));
  const dirty = [...sel].sort().join() !== [...current].sort().join();
  return (
    <Card className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2"><h3 className="font-medium">{person.display_name}</h3>
        <span className="muted text-xs">{current.length ? t("sharing.sharedCount", { count: current.length }) : t("sharing.nothing")}</span></div>
      <fieldset className="grid gap-1 sm:grid-cols-2 lg:grid-cols-3"><legend className="sr-only">{t("sharing.categories", { name: person.display_name })}</legend>
        {categories.map((c) => (
          <label key={c.id} className="flex min-h-11 items-center gap-2 text-sm">
            <input type="checkbox" className="size-5" checked={sel.includes(c.id)} onChange={() => toggle(c.id)} />
            <span>{label(c.id)}{c.sensitive && <span className="ml-1 text-xs text-amber-700 dark:text-amber-300">· {t("sharing.sensitive")}</span>}</span>
          </label>))}
      </fieldset>
      {sel.includes("gps") && <p role="note" className="rounded-xl bg-amber-50 p-2 text-xs text-amber-900 dark:bg-amber-950 dark:text-amber-200">{t("sharing.gpsWarning")}</p>}
      {save.isError && <ErrorBox error={save.error} />}
      <div className="flex gap-2"><Button onClick={() => save.mutate()} disabled={!dirty || save.isPending}>{t("sharing.save")}</Button>
        {current.length > 0 && <Button variant="secondary" onClick={() => { if (confirm(t("sharing.confirmRevoke", { name: person.display_name }))) revoke.mutate(); }}>{t("sharing.revokeAll")}</Button>}</div>
    </Card>
  );
}
