import { HeartPulse } from "lucide-react";
import { useTranslation } from "react-i18next";
import healthConnect from "../assets/brand/health_connect_logo.png";
import { ORIGIN_NAME, unionOrigins, useOrigins, type Origin } from "../lib/origin";

/**
 * Zeigt, woher Daten stammen; bei beiden Plattformen beide Zeichen. Health Connect: offizielles Logo (laut Richtlinie auf
 * hellem Grund, deshalb das weisse Plättchen). Apple: bewusst ein neutrales Symbol mit Namen, kein Apple-Markenzeichen.
 * `full`: Namen ausschreiben.
 */
export function OriginBadge({ origins, full = false, className = "" }: { origins: readonly string[] | undefined; full?: boolean; className?: string }) {
  const { t } = useTranslation();
  const list = unionOrigins([origins]);
  if (!list.length) return null;
  const label = t("origin.label", { names: list.map((o) => ORIGIN_NAME[o]).join(", ") });
  return (
    <span role="img" aria-label={label} title={label} className={`inline-flex shrink-0 flex-wrap items-center gap-1 ${className}`}>
      {list.map((o) => <Mark key={o} origin={o} full={full} />)}
    </span>
  );
}

function Mark({ origin, full }: { origin: Origin; full: boolean }) {
  return (
    <span data-origin={origin} className="inline-flex h-5 items-center gap-1 rounded-full bg-white px-1.5 text-[11px] font-bold leading-none text-slate-800 shadow-sm ring-1 ring-black/10">
      {origin === "health_connect" ? (
        <><img src={healthConnect} alt="" width={14} height={14} className="size-3.5" />{full && <span aria-hidden>{ORIGIN_NAME[origin]}</span>}</>
      ) : (
        <><HeartPulse className="size-3.5" aria-hidden /><span aria-hidden>{full ? ORIGIN_NAME[origin] : "Apple"}</span></>
      )}
    </span>
  );
}

/** Herkunft der genannten Messgrössen (ohne Angabe: aller Daten). */
export function TypeOrigins({ types, full, className }: { types?: string[]; full?: boolean; className?: string }) {
  return <OriginBadge origins={useOrigins(types)} full={full} className={className} />;
}
