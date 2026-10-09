import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Card, ErrorBox, Spinner } from "../ui";
import { Check } from "../reports/Check";
import { PushControls } from "./PushControls";
import { api } from "../../lib/api";
import { useNotificationSettings, type KindSetting, type NotificationSettings as Settings } from "../../lib/notifications";

/** Einstellungen-Tab «Benachrichtigungen»: Push-Anmeldung dieses Geräts und Arten ein/aus. */
export function NotificationSettings() {
  const { t } = useTranslation();
  const qc = useQueryClient();
  const q = useNotificationSettings();
  const [local, setLocal] = useState<KindSetting[] | null>(null); // sofortige Anzeige, bis der Server bestätigt hat
  const save = useMutation({
    mutationFn: (kinds: KindSetting[]) => api<Settings>("/notifications/settings", { method: "PUT", body: { kinds } }),
    onSuccess: (data) => qc.setQueryData(["notifications", "settings"], data),
    onSettled: () => setLocal(null),
    onError: () => void qc.invalidateQueries({ queryKey: ["notifications", "settings"] }),
  });
  const kinds = local ?? q.data?.kinds ?? [];
  const patch = (kind: KindSetting["kind"], p: Partial<KindSetting>) => {
    const next = kinds.map((k) => (k.kind === kind ? { ...k, ...p } : k));
    setLocal(next);
    save.mutate(next);
  };

  return (
    <div className="space-y-4">
      <PushControls />
      <Card className="space-y-2" aria-labelledby="ns-title">
        <h2 id="ns-title" className="text-lg font-semibold">{t("notifications.settings.title")}</h2>
        <p className="muted text-sm">{t("notifications.settings.intro")}</p>
        {q.isPending ? <Spinner /> : q.isError ? <ErrorBox error={q.error} /> : (
          <ul className="divide-y" style={{ borderColor: "var(--border)" }}>
            {kinds.map((k) => (
              <li key={k.kind} className="py-2">
                <fieldset className="space-y-0.5">
                  <legend className="text-sm font-medium">{t(`notifications.kind.${k.kind}`)}</legend>
                  <p className="muted text-xs">{t(`notifications.kindHint.${k.kind}`)}</p>
                  <div className="flex flex-wrap gap-x-6">
                    <Check label={t("notifications.settings.inApp")} checked={k.enabled} onChange={(e) => patch(k.kind, { enabled: e.target.checked })} disabled={save.isPending} />
                    <Check label={t("notifications.settings.push")} checked={k.enabled && k.push} onChange={(e) => patch(k.kind, { push: e.target.checked })} disabled={!k.enabled || save.isPending} />
                  </div>
                </fieldset>
              </li>))}
          </ul>
        )}
        {save.isError && <ErrorBox error={save.error} />}
        <p className="muted text-xs">{t("notifications.settings.noAlarm")}</p>
      </Card>
    </div>
  );
}
