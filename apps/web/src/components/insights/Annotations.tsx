import { Trash2 } from "lucide-react";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Button, Card, Input } from "../ui";
import { formatDay } from "../../lib/format";
import { toneColor } from "../../lib/colors";
import { useAnnotationMutations, useAnnotations } from "../../lib/insights";

const SWATCHES = ["heart", "activity", "sleep", "body", "respiratory", "reproductive"] as const;

/** Eigene Ereignisse («Erkältung», «Ferien»); erscheinen als senkrechte Linie in den Diagrammen. */
export function AnnotationsPanel() {
  const { t } = useTranslation();
  const list = useAnnotations();
  const { create, remove } = useAnnotationMutations();
  const today = new Date().toLocaleDateString("sv-SE");
  const [day, setDay] = useState(today);
  const [title, setTitle] = useState("");
  const [note, setNote] = useState("");
  const [tone, setTone] = useState<(typeof SWATCHES)[number]>("heart");
  if (list.isError) return null;
  const submit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!title.trim()) return;
    create.mutate({ day, title: title.trim(), note: note.trim() || null, color: toneColor(tone) }, { onSuccess: () => { setTitle(""); setNote(""); } });
  };
  return (
    <Card className="space-y-3">
      <h2 className="panel-title">{t("ann.title")}</h2>
      <p className="muted text-xs">{t("ann.hint")}</p>
      <form onSubmit={submit} className="grid gap-3 sm:grid-cols-[9rem_1fr_1fr_auto] sm:items-end">
        <Input label={t("ann.day")} type="date" value={day} max={today} onChange={(e) => setDay(e.target.value)} required />
        <Input label={t("ann.name")} value={title} maxLength={120} onChange={(e) => setTitle(e.target.value)} required />
        <Input label={t("ann.note")} value={note} maxLength={1000} onChange={(e) => setNote(e.target.value)} />
        <Button type="submit" disabled={create.isPending || !title.trim()}>{t("ann.add")}</Button>
      </form>
      <div className="flex items-center gap-2" role="group" aria-label={t("ann.color")}>
        {SWATCHES.map((s) => (
          <button key={s} type="button" aria-label={s} aria-pressed={tone === s} onClick={() => setTone(s)}
            className="size-6 rounded-full border-2" style={{ background: toneColor(s), borderColor: tone === s ? "var(--text)" : "transparent" }} />
        ))}
      </div>
      {list.data && list.data.length === 0 && <p className="muted text-sm">{t("ann.none")}</p>}
      <ul className="space-y-1.5">
        {list.data?.map((a) => (
          <li key={a.id} className="flex items-center gap-3 rounded-md border px-3 py-2 text-sm" style={{ borderColor: "var(--border)", borderLeft: `3px solid ${a.color ?? "var(--accent)"}` }}>
            <span className="muted w-24 shrink-0 text-xs">{formatDay(a.day)}</span>
            <span className="flex-1"><span className="font-medium">{a.title}</span>{a.note && <span className="muted"> – {a.note}</span>}</span>
            <button type="button" className="hover-bg rounded p-1.5" aria-label={t("ann.remove", { title: a.title })} onClick={() => remove.mutate(a.id)}><Trash2 className="size-4" aria-hidden /></button>
          </li>
        ))}
      </ul>
    </Card>
  );
}
