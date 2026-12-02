import { TypeOrigins } from "../OriginBadge";
import { ChevronDown, ClipboardCheck, MessageCircle } from "lucide-react";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { useAiStatus } from "../ai/api";
import { usePanels } from "../Panels";
import { useGoalName } from "../../lib/goalNames";
import { useCheckup, type CheckupFinding, type CheckupSeverity } from "../../lib/insights";
import { findingText } from "./checkupText";

const TONE: Record<CheckupSeverity | "ok" | "no_data", string> = {
  attention: "var(--bad)", notice: "var(--warn)", info: "var(--muted)", positive: "var(--ok)", ok: "var(--ok)", no_data: "var(--muted)",
};
const VISIBLE = 4;

function Dot({ tone }: { tone: string }) {
  return <span aria-hidden className="inline-block size-2.5 shrink-0 rounded-full" style={{ background: tone }} />;
}

function Finding({ f, text }: { f: CheckupFinding; text: string }) {
  const { t } = useTranslation();
  const advice = f.advice.filter((a) => a !== "see_doctor");
  return (
    <li className="rounded-2xl p-3" style={{ background: "color-mix(in srgb, var(--text) 5%, transparent)" }}>
      <div className="flex items-start gap-2">
        <span className="mt-1.5"><Dot tone={TONE[f.severity]} /></span>
        <div className="min-w-0">
          <p className="text-xs font-bold uppercase tracking-wide" style={{ color: TONE[f.severity] }}>{t(`checkup.severity.${f.severity}`)}</p>
          <p className="mt-0.5 text-sm">{text}</p>
          {advice.length > 0 && (
            <div className="mt-2">
              <p className="muted text-xs font-semibold">{t("checkup.help")}</p>
              <ul className="mt-0.5 list-disc space-y-0.5 pl-5 text-sm">
                {advice.slice(0, 2).map((a) => <li key={a}>{t(`checkup.advice.${a}`)}</li>)}
              </ul>
            </div>
          )}
          {f.see_doctor && <p className="mt-2 text-sm font-semibold">{t("checkup.doctor")}</p>}
        </div>
      </div>
    </li>
  );
}

/** Check-up über alle Bereiche: Statuschips je Bereich, die wichtigsten Auffälligkeiten mit Hilfen und was gut läuft.
 *  Regelbasiert und ohne KI; der Coach kann den Befund danach persönlich einordnen. Ohne ausgewertete Daten unsichtbar. */
export function CheckupCard({ className = "" }: { className?: string }) {
  const { t } = useTranslation();
  const q = useCheckup();
  const ai = useAiStatus();
  const { openCoach } = usePanels();
  const name = useGoalName();
  const [all, setAll] = useState(false);
  if (q.isPending || q.isError || q.data.coverage.metrics_evaluated === 0) return null;
  const c = q.data;
  const concerns = c.findings.filter((f) => f.severity !== "positive");
  const positives = c.findings.filter((f) => f.severity === "positive");
  const shown = all ? concerns : concerns.slice(0, VISIBLE);
  const areas = c.areas.filter((a) => a.status !== "no_data");
  return (
    <section className={`panel flex flex-col gap-4 p-5 ${className}`} aria-label={t("checkup.title")}>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="flex items-center gap-2 text-base font-bold"><ClipboardCheck className="size-5" aria-hidden />{t("checkup.title")}<TypeOrigins /></h2>
          <p className="muted mt-0.5 text-sm">{t("checkup.subtitle")}</p>
        </div>
        {ai.data?.enabled && (
          <button type="button" onClick={() => openCoach({ screen: "dashboard" }, t("checkup.prompt"))}
            className="btn-grad inline-flex min-h-10 items-center gap-2 rounded-full px-4 text-sm font-semibold">
            <MessageCircle className="size-4" aria-hidden />{t("checkup.askCoach")}
          </button>
        )}
      </div>

      <ul className="flex flex-wrap gap-2" aria-label={t("checkup.areas")}>
        {areas.map((a) => (
          <li key={a.area} className="inline-flex min-h-8 items-center gap-2 rounded-full px-3 text-sm"
            style={{ background: "color-mix(in srgb, var(--text) 6%, transparent)" }}>
            <Dot tone={TONE[a.status]} />
            <span className="font-semibold">{t(`checkup.area.${a.area}`)}</span>
            <span className="muted text-xs">{t(`checkup.status.${a.status}`)}</span>
          </li>
        ))}
      </ul>

      {concerns.length === 0 ? <p className="text-sm">{t("checkup.none")}</p> : (
        <>
          <ul className="grid gap-2 lg:grid-cols-2">
            {shown.map((f) => <Finding key={f.id} f={f} text={findingText(t, f, name)} />)}
          </ul>
          {concerns.length > VISIBLE && (
            <button type="button" onClick={() => setAll((v) => !v)} aria-expanded={all}
              className="hover-bg inline-flex min-h-9 items-center gap-1 self-start rounded-full px-3 text-sm font-semibold">
              <ChevronDown className={`size-4 transition ${all ? "rotate-180" : ""}`} aria-hidden />
              {all ? t("checkup.showLess") : t("checkup.showAll", { n: concerns.length })}
            </button>
          )}
        </>
      )}

      {positives.length > 0 && (
        <div>
          <h3 className="text-sm font-bold">{t("checkup.positives")}</h3>
          <ul className="mt-1 space-y-1 text-sm">
            {positives.map((f) => (
              <li key={f.id} className="flex items-start gap-2"><span className="mt-1.5"><Dot tone={TONE.positive} /></span>{findingText(t, f, name)}</li>
            ))}
          </ul>
        </div>
      )}

      <p className="muted text-xs">
        {t("checkup.coverage", { n: c.coverage.metrics_evaluated, total: c.coverage.metrics_total })} · {t("checkup.note")}
      </p>
    </section>
  );
}
