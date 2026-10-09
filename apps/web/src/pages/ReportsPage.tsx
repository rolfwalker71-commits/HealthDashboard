import { useMutation, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, Download, FileText, Trash2 } from "lucide-react";
import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";
import { Link, useNavigate, useParams } from "react-router-dom";
import { Check } from "../components/reports/Check";
import { ReportView } from "../components/reports/ReportView";
import { Button, Card, Empty, ErrorBox, Input, PageHeader, Segmented, Spinner } from "../components/ui";
import { api } from "../lib/api";
import { useAuth } from "../lib/auth";
import { formatDateTime, isoDay } from "../lib/format";
import {
  downloadReport, useReport, useReports, useSchedules, validateCustomRange,
  type Report, type ReportKind, type Schedule,
} from "../lib/reports";

export function ReportsPage() {
  const { t } = useTranslation();
  const { user } = useAuth();
  const list = useReports();
  const tz = user?.timezone ?? "Europe/Zurich";
  return (
    <div className="space-y-6">
      <PageHeader title={t("nav.reports")} />
      <p className="muted -mt-2 text-sm">{t("reports.intro")}</p>
      <NewReport />
      <section aria-labelledby="rp-list" className="space-y-3">
        <h2 id="rp-list" className="text-lg font-semibold">{t("reports.listTitle")}</h2>
        {list.isPending ? <Spinner /> : list.isError ? <ErrorBox error={list.error} /> : list.data.length === 0 ? <Empty>{t("reports.empty")}</Empty> : (
          <ul className="grid gap-2">{list.data.map((r) => (
            <li key={r.id}>
              <Link to={`/berichte/${r.id}`} className="surface flex min-h-14 items-center gap-3 rounded-2xl px-4 py-2">
                <FileText className="size-5 shrink-0 text-brand-600" aria-hidden />
                <span className="min-w-0 flex-1"><span className="block truncate font-medium">{r.title}</span>
                  <span className="muted block text-xs">{t("reports.createdOn", { date: formatDateTime(r.created_at, tz) })}{r.automatic ? ` · ${t("reports.automatic")}` : ""}</span></span>
                <span className="muted hidden text-xs sm:block">{t(`reports.kind.${r.kind}`)}</span>
              </Link>
            </li>))}</ul>
        )}
      </section>
      <Schedules />
    </div>
  );
}

function NewReport() {
  const { t } = useTranslation();
  const nav = useNavigate();
  const qc = useQueryClient();
  const today = isoDay(new Date());
  const [kind, setKind] = useState<ReportKind>("weekly");
  const [start, setStart] = useState("");
  const [end, setEnd] = useState(today);
  const [ai, setAi] = useState(false);
  const problem = kind === "custom" ? validateCustomRange(start, end, today) : null;
  const create = useMutation({
    mutationFn: () => api<Report>("/reports", { body: { kind, include_ai: ai, ...(kind === "custom" ? { start, end } : {}) } }),
    onSuccess: (r) => { void qc.invalidateQueries({ queryKey: ["reports"] }); nav(`/berichte/${r.id}`); },
  });
  const submit = (e: FormEvent) => { e.preventDefault(); if (!problem) create.mutate(); };
  return (
    <Card className="space-y-4">
      <form onSubmit={submit} className="space-y-4" aria-labelledby="rp-new">
        <h2 id="rp-new" className="text-lg font-semibold">{t("reports.new")}</h2>
        <Segmented label={t("reports.kindLabel")} value={kind} onChange={setKind} options={(["weekly", "monthly", "custom"] as const).map((k) => ({ value: k, label: t(`reports.kind.${k}`) }))} />
        <p className="muted text-sm">{t(`reports.kindHint.${kind}`)}</p>
        {kind === "custom" && (
          <div className="grid gap-3 sm:grid-cols-2">
            <Input label={t("reports.start")} type="date" value={start} max={today} onChange={(e) => setStart(e.target.value)} required />
            <Input label={t("reports.end")} type="date" value={end} max={today} onChange={(e) => setEnd(e.target.value)} required />
          </div>
        )}
        {problem && start && <p role="alert" className="text-sm text-red-700 dark:text-red-300">{t(`reports.range.${problem}`)}</p>}
        <Check label={t("reports.withAi")} hint={t("reports.withAiHint")} checked={ai} onChange={(e) => setAi(e.target.checked)} />
        <div className="flex flex-wrap items-center gap-3">
          <Button type="submit" disabled={create.isPending || !!problem}>{create.isPending ? t("reports.creating") : t("reports.create")}</Button>
          {create.isError && <ErrorBox error={create.error} />}
        </div>
      </form>
    </Card>
  );
}

function Schedules() {
  const { t } = useTranslation();
  const qc = useQueryClient();
  const q = useSchedules();
  const [local, setLocal] = useState<Schedule[] | null>(null); // sofortige Anzeige, bis der Server bestätigt hat
  const save = useMutation({
    mutationFn: (schedules: Schedule[]) => api("/reports/schedules", { method: "PUT", body: { schedules } }),
    onSuccess: (_, schedules) => qc.setQueryData(["reports", "schedules"], { schedules }),
    onSettled: () => { setLocal(null); void qc.invalidateQueries({ queryKey: ["reports", "schedules"] }); },
  });
  if (q.isPending) return <Spinner />;
  if (q.isError) return <ErrorBox error={q.error} />;
  const items = local ?? q.data.schedules;
  const change = (kind: Schedule["kind"], patch: Partial<Schedule>) => {
    const next = items.map((s) => ({ kind: s.kind, enabled: s.enabled, include_ai: s.include_ai, ...(s.kind === kind ? patch : {}) }));
    setLocal(next);
    save.mutate(next);
  };
  return (
    <section aria-labelledby="rp-sched" className="space-y-3">
      <h2 id="rp-sched" className="text-lg font-semibold">{t("reports.schedules.title")}</h2>
      <Card className="space-y-2">
        <p className="muted text-sm">{t("reports.schedules.intro")}</p>
        {items.map((s) => (
          <fieldset key={s.kind} className="rounded-xl border p-3" style={{ borderColor: "var(--border)" }}>
            <legend className="px-1 text-sm font-medium">{t(`reports.schedules.${s.kind}`)}</legend>
            <Check label={t("reports.schedules.enabled")} hint={t(`reports.schedules.${s.kind}Hint`)} checked={s.enabled} onChange={(e) => change(s.kind, { enabled: e.target.checked })} disabled={save.isPending} />
            <Check label={t("reports.withAi")} checked={s.include_ai} disabled={!s.enabled || save.isPending} onChange={(e) => change(s.kind, { include_ai: e.target.checked })} />
          </fieldset>
        ))}
        {save.isError && <ErrorBox error={save.error} />}
      </Card>
    </section>
  );
}

export function ReportDetailPage() {
  const { t } = useTranslation();
  const { id } = useParams();
  const nav = useNavigate();
  const qc = useQueryClient();
  const { user } = useAuth();
  const q = useReport(id);
  const [dlError, setDlError] = useState<unknown>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const remove = useMutation({
    mutationFn: () => api(`/reports/${id}`, { method: "DELETE" }),
    onSuccess: () => { void qc.invalidateQueries({ queryKey: ["reports"] }); nav("/berichte"); },
  });
  const download = async (format: "pdf" | "csv" | "json") => {
    setDlError(null); setBusy(format);
    try { await downloadReport(id!, format); } catch (e) { setDlError(e); } finally { setBusy(null); }
  };
  if (q.isPending) return <Spinner />;
  if (q.isError) return <div className="space-y-3"><Link to="/berichte" className="inline-flex min-h-11 items-center gap-1 text-sm underline"><ArrowLeft className="size-4" aria-hidden />{t("nav.reports")}</Link><ErrorBox error={q.error} /></div>;
  const r = q.data;
  return (
    <div className="space-y-4">
      <Link to="/berichte" className="inline-flex min-h-11 items-center gap-1 text-sm text-brand-700 underline dark:text-brand-300"><ArrowLeft className="size-4" aria-hidden />{t("nav.reports")}</Link>
      <PageHeader title={r.title} actions={
        <>
          {(["pdf", "csv", "json"] as const).map((f) => (
            <Button key={f} variant="secondary" onClick={() => void download(f)} disabled={busy !== null} aria-label={t("reports.download", { format: f.toUpperCase() })}>
              <Download className="size-4" aria-hidden />{f.toUpperCase()}
            </Button>))}
          <Button variant="ghost" onClick={() => { if (confirm(t("reports.confirmDelete"))) remove.mutate(); }} aria-label={t("reports.delete")}><Trash2 className="size-4" aria-hidden /></Button>
        </>} />
      {dlError ? <ErrorBox error={dlError} /> : null}
      {remove.isError && <ErrorBox error={remove.error} />}
      <ReportView report={r} timeZone={user?.timezone ?? "Europe/Zurich"} />
    </div>
  );
}
