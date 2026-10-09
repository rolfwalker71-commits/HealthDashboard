import { useQuery } from "@tanstack/react-query";
import { api } from "./api";
import { currentLang } from "../i18n";
import type { Catalog, CatalogType, Dashboard, Latest, Series, TypeSummary } from "./types";
import type { Bucket } from "./range";
import { typeName } from "./catalog";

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
