import { useQuery } from "@tanstack/react-query";
import { api } from "./api";
import { currentLang } from "../i18n";
import { useCatalogMap } from "./queries";
import type { VirtualSeries } from "./types";

/** Anzeigename einer Ziel-Kennzahl (HealthKit-Typ oder `virtual:*`) in der aktuellen Sprache. */
export function useGoalName() {
  const { name } = useCatalogMap();
  const virt = useQuery({ queryKey: ["analysis", "catalog"], queryFn: () => api<VirtualSeries[]>("/analysis/catalog"), staleTime: Infinity });
  const lang = currentLang();
  return (metric: string) => virt.data?.find((v) => v.id === metric)?.name[lang] ?? name(metric);
}
