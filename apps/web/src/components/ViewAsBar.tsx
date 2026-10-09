import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Eye } from "lucide-react";
import { useSyncExternalStore } from "react";
import { useTranslation } from "react-i18next";
import { Select } from "./ui";
import { api, getViewAs, setViewAs, subscribeViewAs } from "../lib/api";

interface Shared { owner: { id: string; display_name: string }; categories: string[] }
const KEEP = new Set(["catalog", "config", "dashboards", "devices", "sessions", "admin", "sync", "sharing"]);

/** Auswahl «Daten von …» (nur sichtbar, wenn jemand Daten mit mir teilt) und Hinweisband bei fremder Ansicht. */
export function ViewAsBar() {
  const { t } = useTranslation();
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["sharing", "with-me"], queryFn: () => api<Shared[]>("/sharing/shared-with-me") });
  const current = useSyncExternalStore(subscribeViewAs, getViewAs);
  const list = q.data ?? [];
  if (list.length === 0 && !current) return null;
  const active = list.find((x) => x.owner.id === current);

  const change = (id: string) => {
    setViewAs(id || null);
    // Nie Daten einer anderen Person aus dem Zwischenspeicher zeigen.
    qc.removeQueries({ predicate: (query) => !KEEP.has(String(query.queryKey[0])) });
    void qc.invalidateQueries();
  };
  return (
    <div className="mb-4 space-y-2">
      <div className="max-w-xs"><Select label={t("sharing.viewAs")} value={current ?? ""} onChange={(e) => change(e.target.value)}>
        <option value="">{t("sharing.myData")}</option>
        {list.map((x) => <option key={x.owner.id} value={x.owner.id}>{x.owner.display_name}</option>)}
      </Select></div>
      {current && (
        <div role="status" className="flex items-start gap-2 rounded-md bg-sky-50 p-3 text-sm text-sky-900 dark:bg-sky-950 dark:text-sky-200">
          <Eye className="mt-0.5 size-4 shrink-0" aria-hidden />
          <span>{t("sharing.banner", { name: active?.owner.display_name ?? "…", categories: (active?.categories ?? []).map((c) => (c === "gps" ? t("sharing.gps") : t(`group.${c}`))).join(", ") })}</span>
        </div>
      )}
    </div>
  );
}
