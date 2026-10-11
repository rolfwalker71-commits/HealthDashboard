import { useTranslation } from "react-i18next";
import { Button, Card, ErrorBox, Spinner } from "../ui";
import { Link } from "react-router-dom";
import { formatNumber } from "../../lib/format";
import { useAiStatus, useCloudVoice, useConsentMutations } from "./api";
import { assistantState, providerKinds } from "./logic";

/** Einstellungen → KI: Status, Zustimmung ansehen und widerrufen, sensible Daten getrennt steuern. */
export function AiSettingsTab() {
  const { t } = useTranslation();
  const status = useAiStatus();
  const { grant, revoke } = useConsentMutations();
  const cloud = useCloudVoice();
  if (status.isPending) return <Spinner />;
  if (status.isError) return <ErrorBox error={status.error} />;
  const s = status.data;
  const state = assistantState(s);
  return (
    <div className="max-w-xl space-y-4">
      <Card className="space-y-3">
        <h3 className="font-medium">{t("ai.settings.title")}</h3>
        <p className="muted text-sm">{t("ai.settings.intro")}</p>
        <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1 text-sm">
          <dt className="muted">{t("ai.settings.status")}</dt>
          <dd data-testid="ai-state">{t(`ai.settings.state.${state}`)}</dd>
          <dt className="muted">{t("ai.settings.models")}</dt>
          <dd>{s.models.length ? s.models.map((m) => m.name).join(", ") : "–"}</dd>
          <dt className="muted">{t("ai.settings.providers")}</dt>
          <dd>{providerKinds(s).map((k) => t(`ai.provider.${k}`)).join(", ") || "–"}</dd>
          <dt className="muted">{t("ai.settings.consentGeneral")}</dt>
          <dd>{s.consent.general ? t("ai.settings.granted") : t("ai.settings.notGranted")}</dd>
          <dt className="muted">{t("ai.settings.consentSensitive")}</dt>
          <dd>{s.consent.sensitive ? t("ai.settings.granted") : t("ai.settings.notGranted")}</dd>
          <dt className="muted">{t("ai.settings.version")}</dt>
          <dd>{formatNumber(Number(s.consent.text_version) || 0, 0)}</dd>
        </dl>
        {state === "disabled" && <p className="text-sm">{t("ai.disabled.body")}</p>}
        {state === "needs_consent" && <Link className="inline-block text-sm underline" to="/assistent">{t("ai.settings.giveConsent")}</Link>}
        {s.consent.general && (
          <div className="space-y-3 border-t pt-3" style={{ borderColor: "var(--border)" }}>
            <label className="flex min-h-11 items-start gap-3 text-sm">
              <input type="checkbox" className="mt-0.5 size-5 shrink-0" checked={s.consent.sensitive} disabled={grant.isPending}
                onChange={(e) => grant.mutate({ sensitive: e.target.checked })} />
              <span><span className="font-medium">{t("ai.consent.sensitiveLabel")}</span><br /><span className="muted">{t("ai.consent.sensitiveHelp")}</span></span>
            </label>
            {s.voice?.cloud_available && (
              <label className="flex min-h-11 items-start gap-3 text-sm">
                <input type="checkbox" className="mt-0.5 size-5 shrink-0" checked={!!s.consent.cloud_voice} disabled={cloud.isPending}
                  onChange={(e) => cloud.mutate(e.target.checked)} />
                <span><span className="font-medium">{t("coach.speech.cloud")}</span><br /><span className="muted">{t("coach.speech.cloudAsk")}</span></span>
              </label>
            )}
            <Button variant="danger" disabled={revoke.isPending}
              onClick={() => { if (window.confirm(t("ai.settings.confirmRevoke"))) revoke.mutate(); }}>
              {t("ai.settings.revoke")}
            </Button>
            <p className="muted text-xs">{t("ai.settings.revokeNote")}</p>
          </div>
        )}
        {(grant.isError || revoke.isError || cloud.isError) && <ErrorBox error={grant.error ?? revoke.error ?? cloud.error} />}
      </Card>
      <Card className="text-sm"><p>{t("ai.disclaimer")}</p></Card>
    </div>
  );
}
