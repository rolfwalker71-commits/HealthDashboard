import { CircleHelp, MessageCircle } from "lucide-react";
import { useMemo } from "react";
import { useTranslation } from "react-i18next";
import { usePanels, type CoachContext } from "./Panels";
import { GROUP_ORDER } from "../lib/catalog";
import { useCatalogMap, useTypesWithData } from "../lib/queries";
import { inkColor } from "../lib/colors";
import { toneOfType, typeKey } from "../lib/spark";

export interface MetricText { what: string; reading?: string; influences?: string }
export interface GroupText { title: string; intro: string; how: string; watch: string }
export interface TermText { title: string; body: string }

/** Zugriff auf das Erklärlexikon (i18n «glossary.*»). Fehlende Einträge liefern null, die Oberfläche zeigt dann nichts Falsches. */
export function useGlossary() {
  const { t, i18n } = useTranslation();
  return useMemo(() => {
    const opt = (k: string) => (i18n.exists(k) ? t(k) : undefined);
    return {
      metric(type: string): MetricText | null {
        const k = typeKey(type);
        return i18n.exists(`glossary.metric.${k}.what`)
          ? { what: t(`glossary.metric.${k}.what`), reading: opt(`glossary.metric.${k}.reading`), influences: opt(`glossary.metric.${k}.influences`) } : null;
      },
      group(group: string): GroupText | null {
        return i18n.exists(`glossary.group.${group}.intro`)
          ? { title: t(`glossary.group.${group}.title`), intro: t(`glossary.group.${group}.intro`), how: opt(`glossary.group.${group}.how`) ?? "", watch: opt(`glossary.group.${group}.watch`) ?? "" } : null;
      },
      term(term: string): TermText | null {
        return i18n.exists(`glossary.term.${term}.body`) ? { title: t(`glossary.term.${term}.title`), body: t(`glossary.term.${term}.body`) } : null;
      },
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [t, i18n, i18n.language]);
}

/** Kleiner «?»-Knopf neben Überschriften und Kennzahlen: öffnet die Erklärung im Fly-in. */
export function HelpButton({ label, onClick, onColor = false }: { label: string; onClick: () => void; onColor?: boolean }) {
  return (
    <button type="button" onClick={(e) => { e.stopPropagation(); onClick(); }} aria-label={label} title={label}
      className={`inline-grid size-7 shrink-0 place-items-center rounded-full ${onColor ? "bg-white/20 text-white hover:bg-white/30" : "hover-bg muted"}`}>
      <CircleHelp className="size-4" aria-hidden />
    </button>
  );
}

/** Öffnet den Coach mit Kontext und einer vorformulierten Frage. */
export function AskCoachButton({ context, prompt, label, className = "" }: { context?: CoachContext; prompt: string; label?: string; className?: string }) {
  const { t } = useTranslation();
  const { openCoach } = usePanels();
  return (
    <button type="button" onClick={() => openCoach(context, prompt)}
      className={`btn-grad inline-flex min-h-11 items-center justify-center gap-2 rounded-full px-5 text-sm font-semibold ${className}`}>
      <MessageCircle className="size-4" aria-hidden />{label ?? t("coach.ask")}
    </button>
  );
}

function Block({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section className="space-y-1">
      <h3 className="text-xs font-bold uppercase tracking-[.1em] muted">{title}</h3>
      <p className="text-[15px] leading-relaxed">{children}</p>
    </section>
  );
}

/** «Was bedeutet das?» zu einem Messwert (Text aus dem Lexikon, ohne KI). */
export function MetricExplainer({ type }: { type: string }) {
  const { t } = useTranslation();
  const g = useGlossary();
  const text = g.metric(type);
  if (!text) return null;
  return (
    <section aria-label={t("explain.metricTitle")} className="space-y-3 rounded-[18px] p-4" style={{ background: "var(--surface-2)" }}>
      <h3 className="panel-title">{t("explain.metricTitle")}</h3>
      <Block title={t("explain.what")}>{text.what}</Block>
      {text.reading && <Block title={t("explain.reading")}>{text.reading}</Block>}
      {text.influences && <Block title={t("explain.influences")}>{text.influences}</Block>}
    </section>
  );
}

/** Erklärung einer Kategorie mit den enthaltenen Messwerten (je ein Satz), jeder öffnet seine Details. */
export function GroupExplainer({ group }: { group: string }) {
  const { t } = useTranslation();
  const g = useGlossary();
  const { map, name } = useCatalogMap();
  const withData = useTypesWithData();
  const { openMetric } = usePanels();
  const text = g.group(group);
  const items = useMemo(() => (withData.data ?? [])
    .map((x) => map.get(x.type))
    .filter((s): s is NonNullable<typeof s> => !!s && s.group === group && s.kind !== "workout")
    .sort((a, b) => name(a.id).localeCompare(name(b.id))), [withData.data, map, name, group]);
  return (
    <div className="space-y-5">
      {text ? (
        <>
          <p className="text-[17px] leading-relaxed">{text.intro}</p>
          {text.how && <Block title={t("explain.howToRead")}>{text.how}</Block>}
          {text.watch && <Block title={t("explain.whenDoctor")}>{text.watch}</Block>}
        </>
      ) : <p className="muted text-sm">{t("explain.none")}</p>}
      {items.length > 0 && (
        <section className="space-y-2" aria-label={t("explain.inCategory")}>
          <h3 className="text-xs font-bold uppercase tracking-[.1em] muted">{t("explain.inCategory")}</h3>
          <ul className="space-y-2">
            {items.map((s) => {
              const m = g.metric(s.id);
              return (
                <li key={s.id}>
                  <button type="button" onClick={() => openMetric(s.id)} className="hover-bg w-full rounded-2xl p-3.5 text-left" style={{ background: "var(--surface-2)", borderLeft: `5px solid ${inkColor(toneOfType(s.id, s.group))}` }}>
                    <span className="block font-semibold">{name(s.id)}</span>
                    {m && <span className="muted mt-0.5 block text-sm">{m.what}</span>}
                  </button>
                </li>
              );
            })}
          </ul>
        </section>
      )}
    </div>
  );
}

export function TermExplainer({ term }: { term: string }) {
  const g = useGlossary();
  const { t } = useTranslation();
  const text = g.term(term);
  return text ? <p className="text-[17px] leading-relaxed">{text.body}</p> : <p className="muted text-sm">{t("explain.none")}</p>;
}

/** Reihenfolge der Kategorien in Listen. */
export const groupRank = (g: string) => { const i = GROUP_ORDER.indexOf(g); return i < 0 ? 99 : i; };
