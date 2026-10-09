import { ShieldCheck } from "lucide-react";
import { useId, useState } from "react";
import { useTranslation } from "react-i18next";
import { Button, Card, ErrorBox } from "../ui";
import { useConsentMutations, type AiStatus } from "./api";
import { canGrant, providerKinds } from "./logic";

/** Verständliche, widerrufbare Zustimmung vor der ersten Nutzung. Sensible Daten sind eine getrennte Option. */
export function ConsentCard({ status, onGranted }: { status: AiStatus; onGranted?: () => void }) {
  const { t } = useTranslation();
  const id = useId();
  const { grant } = useConsentMutations();
  const [understood, setUnderstood] = useState(false);
  const [sensitive, setSensitive] = useState(false);
  const kinds = providerKinds(status);
  const points = ["what", "who", "clinical", "noDiagnosis", "revoke"] as const;
  return (
    <Card role="region" aria-labelledby={`${id}-t`} className="mx-auto max-w-2xl space-y-4">
      <div className="flex items-center gap-2">
        <ShieldCheck className="size-6 text-brand-700 dark:text-brand-300" aria-hidden />
        <h2 id={`${id}-t`} className="text-lg font-semibold">{t("ai.consent.title")}</h2>
      </div>
      <p className="text-sm">{t("ai.consent.intro")}</p>
      <ul className="list-disc space-y-2 pl-5 text-sm">
        {points.map((p) => <li key={p}>{t(`ai.consent.point.${p}`)}</li>)}
        <li>
          {t("ai.consent.point.providers")}{" "}
          <strong>{kinds.map((k) => t(`ai.provider.${k}`)).join(", ")}</strong>
        </li>
      </ul>
      <div className="space-y-1">
        <label className="flex min-h-11 items-start gap-3 text-sm">
          <input type="checkbox" className="mt-0.5 size-5 shrink-0" checked={understood} onChange={(e) => setUnderstood(e.target.checked)} />
          <span>{t("ai.consent.understood")}</span>
        </label>
        <label className="flex min-h-11 items-start gap-3 text-sm">
          <input type="checkbox" className="mt-0.5 size-5 shrink-0" checked={sensitive} onChange={(e) => setSensitive(e.target.checked)} />
          <span><span className="font-medium">{t("ai.consent.sensitiveLabel")}</span><br /><span className="muted">{t("ai.consent.sensitiveHelp")}</span></span>
        </label>
      </div>
      {grant.isError && <ErrorBox error={grant.error} />}
      <Button disabled={!canGrant({ understood, sensitive }) || grant.isPending}
        onClick={() => grant.mutate({ sensitive }, { onSuccess: () => onGranted?.() })}>
        {t("ai.consent.accept")}
      </Button>
    </Card>
  );
}
