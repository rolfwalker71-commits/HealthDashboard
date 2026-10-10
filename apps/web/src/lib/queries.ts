import { useQueries, useQuery } from "@tanstack/react-query";
import { api } from "./api";
import { currentLang } from "../i18n";
import type { Catalog, CatalogType, Dashboard, Latest, Series, TypeSummary } from "./types";
import type { Bucket } from "./range";
import { typeName } from "./catalog";
import { useMemo } from "react";

export const useCatalog = () =>
  useQuery({ queryKey: ["catalog"], queryFn: () => api<Catalog>("/sync/catalog"), staleTime: Infinity });

export function useCatalogMap() {
  const q = useCatalog();
  const map = new Map<string, CatalogType>((q.data?.types ?? []).map((t) => [t.id, t]));
  return { ...q, map, name: (id: string) => typeName(map.get(id), id, currentLang()) };
}

export const useTypesWithData = () =>
  useQuery({ queryKey: ["data", "types"], queryFn: () => api<TypeSummary[]>("/data/types") });

export const useSeries = (type: string, from: string | undefined, to: string | undefined, bucket: Bucket) =>
  useQuery({
    queryKey: ["data", "series", type, from, to, bucket],
    queryFn: () => api<Series>(`/data/series?type=${encodeURIComponent(type)}&bucket=${bucket}${from ? `&from=${from}` : ""}${to ? `&to=${to}` : ""}`),
    enabled: !!type,
  });

export const useLatest = (types: string[]) =>
  useQuery({
    queryKey: ["data", "latest", types.join(",")],
    queryFn: () => api<Latest[]>(`/data/latest?types=${types.map(encodeURIComponent).join(",")}`),
    enabled: types.length > 0,
  });

export const useDashboards = () =>
  useQuery({ queryKey: ["dashboards"], queryFn: () => api<Dashboard[]>("/dashboards") });

export interface AppConfig { map: { provider: "apple" | "osm"; tiles: string[]; attribution: string } }
export const useAppConfig = () => useQuery({ queryKey: ["config"], queryFn: () => api<AppConfig>("/config"), staleTime: Infinity });

/** Tagesverläufe vieler Messwerte in wenigen Abfragen (höchstens 60 je Aufruf). Antwort: Typ -> Reihe. */
export function useSparklines(types: string[], from: string, to: string) {
  const chunks: string[][] = [];
  for (let i = 0; i < types.length; i += 60) chunks.push(types.slice(i, i + 60));
  const results = useQueries({
    queries: chunks.map((c) => ({
      queryKey: ["data", "sparklines", c.join(","), from, to],
      queryFn: () => api<Series[]>(`/data/sparklines?types=${c.map(encodeURIComponent).join(",")}&from=${from}&to=${to}&bucket=day`),
      staleTime: 60_000,
    })),
  });
  const pending = results.some((r) => r.isPending);
  const error = results.find((r) => r.isError)?.error ?? null;
  const key = results.map((r) => r.dataUpdatedAt).join(",");
  // eslint-disable-next-line react-hooks/exhaustive-deps
  const data = useMemo(() => new Map<string, Series>(results.flatMap((r) => r.data ?? []).map((s) => [s.type, s])), [key]);
  return { data, pending, error };
}
