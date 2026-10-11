import { MessageCircle } from "lucide-react";
import { useTranslation } from "react-i18next";
import { useAiStatus } from "../ai/api";
import { usePanels } from "../Panels";

/** Dunkles Farbfeld mit drei Einstiegsfragen; öffnet den Coach und stellt die Frage sofort. Ohne eingerichtete KI unsichtbar. */
export function CoachTile({ className = "" }: { className?: string }) {
  const { t } = useTranslation();
  const status = useAiStatus();
  const { openCoach } = usePanels();
  if (!status.data?.enabled) return null;
  const asks = ["checkup", "today", "recovery", "week"] as const;
  return (
    <section className={`tile flex flex-col gap-3 ${className}`} aria-label={t("coach.name")}>
      <div className="flex items-center gap-2">
        <MessageCircle className="size-5" aria-hidden />
        <h2 className="text-base font-bold">{t("coach.name")}</h2>
      </div>
      <p className="tile-muted text-sm">{t("coach.tileIntro")}</p>
      <ul className="mt-auto flex flex-wrap gap-2">
        {asks.map((k) => (
          <li key={k}>
            <button type="button" onClick={() => openCoach({ screen: "dashboard" }, t(`coach.quick.${k}`))}
              className="min-h-10 rounded-full px-4 text-sm font-semibold transition hover:bg-white/30" style={{ background: "rgba(255,255,255,.18)" }}>
              {t(`coach.quick.${k}`)}
            </button>
          </li>
        ))}
        <li>
          <button type="button" onClick={() => openCoach({ screen: "dashboard" })} className="min-h-10 rounded-full bg-white px-4 text-sm font-bold text-[#14161c] hover:opacity-90">{t("coach.openFree")}</button>
        </li>
      </ul>
    </section>
  );
}
