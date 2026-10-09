import { readFileSync, readdirSync, statSync } from "node:fs";
import { join } from "node:path";
import { loadResources } from "./resources";

const de = loadResources("de");
const en = loadResources("en");

function flat(o: Record<string, unknown>, p = ""): string[] {
  return Object.entries(o).flatMap(([k, v]) => (typeof v === "object" && v ? flat(v as Record<string, unknown>, `${p}${k}.`) : [`${p}${k}`]));
}
function sources(dir: string): string[] {
  return readdirSync(dir).flatMap((f) => {
    const p = join(dir, f);
    if (statSync(p).isDirectory()) return f === "test" ? [] : sources(p);
    return /\.(tsx?)$/.test(f) && !f.endsWith(".test.ts") && !f.endsWith(".test.tsx") ? [p] : [];
  });
}

describe("Übersetzungen", () => {
  const deKeys = new Set(flat(de)), enKeys = new Set(flat(en));
  it("Deutsch und Englisch haben dieselben Schlüssel", () => {
    expect([...deKeys].filter((k) => !enKeys.has(k))).toEqual([]);
    expect([...enKeys].filter((k) => !deKeys.has(k))).toEqual([]);
  });
  it("alle im Code verwendeten Schlüssel existieren", () => {
    const used = new Set<string>();
    for (const f of sources(join(__dirname, ".."))) {
      const s = readFileSync(f, "utf8");
      for (const m of s.matchAll(/\bt\(\s*["']([\w.]+)["']/g)) used.add(m[1]);
      for (const m of s.matchAll(/\bt\(\s*`([\w.]+)\$\{/g)) used.add(`${m[1]}*`); // dynamische Präfixe
      for (const m of s.matchAll(/(?:titleKey|key)[=:]\s*["']([\w.]+)["']/g)) used.add(m[1]);
    }
    const missing = [...used].filter((k) => (k.endsWith("*") ? ![...deKeys].some((x) => x.startsWith(k.slice(0, -1))) : !deKeys.has(k)));
    expect(missing).toEqual([]);
  });
  it("enthält nie ein scharfes S (ß)", () => {
    expect(JSON.stringify(de)).not.toContain("ß");
    expect(JSON.stringify(en)).not.toContain("ß");
  });
});
