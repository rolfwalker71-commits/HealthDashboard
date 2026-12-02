import { useQueryClient } from "@tanstack/react-query";
import clsx from "clsx";
import { HeartPulse } from "lucide-react";
import { useSyncExternalStore } from "react";
import { useTranslation } from "react-i18next";
import healthConnect from "../assets/brand/health_connect_logo.png";
import { ORIGIN_NAME, type Origin } from "../lib/origin";
import { getPlatform, setPlatform, subscribePlatform } from "../lib/platform";

const KEEP = new Set(["catalog", "config", "dashboards", "devices", "sessions", "admin", "sync", "sharing"]);

function Logo({ origin }: { origin: Origin }) {
  return (
    <span className="inline-flex size-6 shrink-0 items-center justify-center rounded-full bg-white text-slate-800">
      {origin === "health_connect" ? <img src={healthConnect} alt="" className="size-4" /> : <HeartPulse className="size-4" aria-hidden />}
    </span>
  );
}

/** Wählt, welche Daten alle Auswertungen verwenden: beide Plattformen, nur iOS oder nur Android. */
export function PlatformSwitch() {
  const { t } = useTranslation();
  const qc = useQueryClient();
  const current = useSyncExternalStore(subscribePlatform, getPlatform);
  const change = (v: Origin | null) => {
    if (v === current) return;
    setPlatform(v);
    // Alle Auswertungen neu laden; nie Werte der vorherigen Auswahl stehen lassen.
    void qc.resetQueries({ predicate: (q) => !KEEP.has(String(q.queryKey[0])) });
  };
  const options: { value: Origin | null; label: string; logos: Origin[] }[] = [
    { value: null, label: t("platform.both"), logos: ["apple_health", "health_connect"] },
    { value: "apple_health", label: "iOS", logos: ["apple_health"] },
    { value: "health_connect", label: "Android", logos: ["health_connect"] },
  ];
  return (
    <section className="mb-4 flex flex-col items-center gap-1.5" aria-label={t("platform.title")}>
      <div role="group" aria-label={t("platform.title")} className="grid w-full max-w-xl grid-cols-3 gap-1 rounded-full border-2 p-1"
        style={{ background: "var(--surface)", borderColor: "var(--accent)" }}>
        {options.map((o) => (
          <button key={o.label} type="button" aria-pressed={o.value === current} onClick={() => change(o.value)}
            className={clsx("flex min-h-12 items-center justify-center gap-2 rounded-full px-2 text-base font-bold", o.value === current ? "btn-grad" : "hover-bg")}>
            <span className="flex -space-x-1.5">{o.logos.map((l) => <Logo key={l} origin={l} />)}</span>
            {o.label}
          </button>
        ))}
      </div>
      {current && <p role="status" className="muted text-center text-xs">{t("platform.note", { name: ORIGIN_NAME[current] })}</p>}
    </section>
  );
}
