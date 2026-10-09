// Übersetzungen: de.json / en.json (Basis) plus optionale Teildateien de.<bereich>.json / en.<bereich>.json.
type Dict = { [k: string]: string | Dict };
const files = import.meta.glob("./*.json", { eager: true, import: "default" }) as Record<string, Dict>;

function merge(a: Dict, b: Dict): Dict {
  for (const [k, v] of Object.entries(b)) {
    const cur = a[k];
    a[k] = typeof v === "object" && typeof cur === "object" ? merge(cur, v) : v;
  }
  return a;
}

export function loadResources(lang: "de" | "en"): Dict {
  const out: Dict = {};
  for (const [path, content] of Object.entries(files).sort(([x], [y]) => x.localeCompare(y))) {
    if (new RegExp(`^\\./${lang}(\\.[a-z0-9-]+)?\\.json$`).test(path)) merge(out, structuredClone(content));
  }
  return out;
}
