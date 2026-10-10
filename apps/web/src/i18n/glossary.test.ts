import { readFileSync } from "node:fs";
import { join } from "node:path";
import { loadResources } from "./resources";

type Dict = { [k: string]: string | Dict };
const catalog = JSON.parse(readFileSync(join(__dirname, "../../../../services/api/health_api/data/catalog.json"), "utf8")) as {
  types: { id: string; kind: string; group: string }[];
};
const key = (id: string) => id.replace(/^HK\w+?Identifier/, "");
const GROUPS = ["heart", "activity", "sleep", "body", "mobility", "respiratory", "nutrition", "audio", "mindfulness", "reproductive", "symptoms", "other"];
const TERMS = ["dailyForm", "usualRange", "delta", "trend", "heatmap", "trainingLoad", "sampleCount", "sources"];

describe.each(["de", "en"] as const)("Erklärlexikon (%s)", (lang) => {
  const g = (loadResources(lang).glossary ?? {}) as Dict;
  const metric = (g.metric ?? {}) as Dict;
  it("erklärt jede anzeigbare Messgrösse des Katalogs", () => {
    const need = catalog.types.filter((t) => ["quantity", "category"].includes(t.kind) && !["clinical", "profile"].includes(t.group)).map((t) => key(t.id));
    const missing = need.filter((k) => !(metric[k] && typeof (metric[k] as Dict).what === "string"));
    expect(missing).toEqual([]);
  });
  it("hat zu jeder Kategorie einen Einleitungstext", () => {
    for (const grp of GROUPS) expect(typeof ((g.group as Dict)?.[grp] as Dict)?.intro, grp).toBe("string");
  });
  it("hat die Begriffe der Oberfläche", () => {
    for (const term of TERMS) expect(typeof ((g.term as Dict)?.[term] as Dict)?.body, term).toBe("string");
  });
});
