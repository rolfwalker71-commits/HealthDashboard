import { ChevronRight } from "lucide-react";
import { useTranslation } from "react-i18next";
import { formatDay } from "../../lib/format";
import { useCatalogMap } from "../../lib/queries";
import type { ToolTraceEntry } from "./api";
import { toolStatusKey, traceArgs } from "./logic";

/** Aufklappbare Liste: welche Abfragen der Assistent für die Antwort verwendet hat (ohne Gesundheitswerte). */
export function ToolTrace({ calls }: { calls: ToolTraceEntry[] }) {
  const { t } = useTranslation();
  const { name } = useCatalogMap();
  if (!calls.length) return null;
  const nameOf = (id: string) => (id.startsWith("virtual:") ? t(`ai.virtual.${id.slice(8)}`, { defaultValue: id }) : name(id));
  return (
    <details className="group mt-2 rounded-lg border text-xs" style={{ borderColor: "var(--border)" }}>
      <summary className="flex min-h-9 cursor-pointer list-none items-center gap-1 rounded-lg px-2 muted hover:bg-black/5 dark:hover:bg-white/5">
        <ChevronRight className="size-3.5 transition group-open:rotate-90" aria-hidden />
        {t("ai.trace.summary", { count: calls.length })}
      </summary>
      <ul className="space-y-1 border-t px-3 py-2" style={{ borderColor: "var(--border)" }}>
        {calls.map((c, i) => {
          const st = toolStatusKey(c);
          return (
            <li key={i}>
              <span className="font-medium">{t(`ai.tool.${c.name}`, { defaultValue: c.name })}</span>
              {traceArgs(c, nameOf, formatDay).map((a, j) => <span key={j} className="muted"> · {a}</span>)}
              <span className={st === "ok" ? "text-emerald-700 dark:text-emerald-400" : "text-amber-700 dark:text-amber-400"}> · {t(`ai.trace.${st}`)}</span>
            </li>
          );
        })}
      </ul>
      <p className="muted border-t px-3 py-2" style={{ borderColor: "var(--border)" }}>{t("ai.trace.note")}</p>
    </details>
  );
}
