import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { BellRing, Smartphone } from "lucide-react";
import { useTranslation } from "react-i18next";
import { Button, Card, ErrorBox, Spinner } from "../ui";
import { api } from "../../lib/api";
import { currentSubscription, disablePush, enablePush, pushAvailability, pushErrorKey, readPushEnv } from "../../lib/push";

/** Web-Push für dieses Gerät: Erlaubnis wird erst nach Klick auf «Push aktivieren» angefragt. */
export function PushControls() {
  const { t } = useTranslation();
  const qc = useQueryClient();
  const env = readPushEnv();
  const availability = pushAvailability(env);
  const sub = useQuery({ queryKey: ["push", "subscription"], queryFn: async () => (await currentSubscription()) !== null, enabled: availability === "ok" });
  const refresh = () => { void qc.invalidateQueries({ queryKey: ["push"] }); void qc.invalidateQueries({ queryKey: ["notifications", "settings"] }); };
  const on = useMutation({ mutationFn: enablePush, onSuccess: refresh });
  const off = useMutation({ mutationFn: disablePush, onSuccess: refresh });
  const test = useMutation({ mutationFn: () => api<{ subscriptions: number; delivered: number }>("/push/test", { method: "POST" }) });
  const denied = availability === "ok" && typeof Notification !== "undefined" && Notification.permission === "denied";
  const active = sub.data === true;
  const err = on.error ?? off.error ?? test.error;

  return (
    <Card className="space-y-3" aria-labelledby="push-title">
      <h2 id="push-title" className="flex items-center gap-2 text-lg font-semibold"><BellRing className="size-5 text-brand-600" aria-hidden />{t("push.title")}</h2>
      <p className="muted text-sm">{t("push.intro")}</p>
      {availability === "ios-install" && (
        <div role="note" className="flex gap-3 rounded-md border p-3 text-sm" style={{ borderColor: "var(--border)" }}>
          <Smartphone className="mt-0.5 size-5 shrink-0 text-brand-600" aria-hidden />
          <div><p className="font-medium">{t("push.ios.title")}</p>
            <ol className="mt-1 list-decimal space-y-1 pl-5"><li>{t("push.ios.step1")}</li><li>{t("push.ios.step2")}</li><li>{t("push.ios.step3")}</li></ol></div>
        </div>
      )}
      {availability === "unsupported" && <p role="status" className="text-sm">{t("push.unsupported")}</p>}
      {denied && <p role="status" className="text-sm">{t("push.denied")}</p>}
      {availability === "ok" && (
        <>
          <p role="status" className="text-sm">
            {sub.isPending ? <Spinner /> : active ? t("push.statusOn") : t("push.statusOff")}
          </p>
          <div className="flex flex-wrap gap-2">
            {!active && <Button onClick={() => on.mutate()} disabled={on.isPending || denied || sub.isPending}>{on.isPending ? t("push.activating") : t("push.enable")}</Button>}
            {active && <Button variant="secondary" onClick={() => off.mutate()} disabled={off.isPending}>{t("push.disable")}</Button>}
            {active && <Button variant="secondary" onClick={() => test.mutate()} disabled={test.isPending}>{t("push.test")}</Button>}
          </div>
          {test.data && <p role="status" className="text-sm">{test.data.delivered > 0 ? t("push.testSent") : t("push.testNone")}</p>}
        </>
      )}
      {err ? <p role="alert" className="rounded-md border border-red-300 bg-red-50 p-3 text-sm text-red-800 dark:border-red-900 dark:bg-red-950 dark:text-red-200">
        {on.error ? t(pushErrorKey(on.error)) : <ErrorBox error={err} />}</p> : null}
      <p className="muted text-xs">{t("push.privacy")}</p>
    </Card>
  );
}
