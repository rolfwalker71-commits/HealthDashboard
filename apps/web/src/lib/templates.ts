import type { Widget } from "./types";

const H = "HKQuantityTypeIdentifier";
export type TemplateId = "empty" | "fitness" | "sleep" | "heart";
export const TEMPLATES: TemplateId[] = ["empty", "fitness", "sleep", "heart"];

type W = Pick<Widget, "kind" | "config" | "width" | "height">;
const WANTED: Record<Exclude<TemplateId, "empty">, W[]> = {
  fitness: [
    { kind: "bar", config: { type: `${H}StepCount`, range: "30d", stat: "sum" }, width: 2, height: 1 },
    { kind: "activity_rings", config: {}, width: 1, height: 1 },
    { kind: "bar", config: { type: `${H}ActiveEnergyBurned`, range: "30d", stat: "sum" }, width: 2, height: 1 },
    { kind: "workouts", config: {}, width: 1, height: 1 },
  ],
  sleep: [
    { kind: "sleep", config: {}, width: 1, height: 1 },
    { kind: "number", config: { type: `${H}RestingHeartRate`, stat: "latest" }, width: 1, height: 1 },
    { kind: "trend", config: { type: `${H}HeartRateVariabilitySDNN`, range: "30d", stat: "avg" }, width: 2, height: 1 },
    { kind: "trend", config: { type: `${H}RestingHeartRate`, range: "30d", stat: "avg" }, width: 2, height: 1 },
    { kind: "number", config: { type: `${H}BodyMass`, stat: "latest" }, width: 1, height: 1 },
  ],
  heart: [
    { kind: "number", config: { type: `${H}RestingHeartRate`, stat: "latest" }, width: 1, height: 1 },
    { kind: "number", config: { type: `${H}VO2Max`, stat: "latest" }, width: 1, height: 1 },
    { kind: "trend", config: { type: `${H}HeartRate`, range: "30d", stat: "avg" }, width: 2, height: 1 },
    { kind: "trend", config: { type: `${H}HeartRateVariabilitySDNN`, range: "90d", stat: "avg" }, width: 2, height: 1 },
  ],
};

/** Widgets einer Vorlage; Messwert-Widgets nur, wenn für den Typ Daten vorhanden sind. */
export function templateWidgets(id: TemplateId, available: Set<string>): W[] {
  if (id === "empty") return [];
  return WANTED[id].filter((w) => typeof w.config.type !== "string" || available.has(w.config.type));
}
