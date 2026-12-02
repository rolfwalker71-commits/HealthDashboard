import { useMemo } from "react";
import { useTypesWithData } from "./queries";

/** Plattform, von der Daten stammen. Reihenfolge = Anzeigereihenfolge. */
export const ORIGINS = ["apple_health", "health_connect"] as const;
export type Origin = (typeof ORIGINS)[number];

export const ORIGIN_NAME: Record<Origin, string> = { apple_health: "Apple Health", health_connect: "Health Connect" };

export const unionOrigins = (lists: (readonly string[] | undefined | null)[]): Origin[] => {
  const found = new Set(lists.flatMap((l) => l ?? []));
  return ORIGINS.filter((o) => found.has(o));
};

export const originOfPlatform = (platform: string): Origin | null =>
  platform === "android" ? "health_connect" : platform === "ios" ? "apple_health" : null;

/** Abgeleitete Reihen (virtual:sleep_*) hängen an den Schlafdaten. */
const baseType = (t: string) => (t.startsWith("virtual:sleep") ? "HKCategoryTypeIdentifierSleepAnalysis" : t);

/** Herkunft aller gespeicherten Daten, optional nur für bestimmte Messgrössen (ohne Angabe: alle). */
export function useOrigins(types?: string[]): Origin[] {
  const q = useTypesWithData();
  const key = types?.join(",");
  return useMemo(() => {
    const wanted = key === undefined ? null : new Set(key.split(",").map(baseType));
    return unionOrigins((q.data ?? []).filter((r) => !wanted || wanted.has(r.type)).map((r) => r.origins));
  }, [q.data, key]);
}
