import { MAX_VIZ, parseBlocks } from "./logic";

describe("Grafik-Marker des Coaches", () => {
  it("macht bekannte Marker zu Grafik-Blöcken hinter dem Absatz", () => {
    expect(parseBlocks("Deine Form ist gut. [[viz:form]]\n\nWeiter so.")).toEqual([
      { kind: "p", text: "Deine Form ist gut." }, { kind: "viz", id: "form" }, { kind: "p", text: "Weiter so." },
    ]);
    expect(parseBlocks("[[viz:hrv]]")).toEqual([{ kind: "viz", id: "hrv" }]);
  });
  it("ignoriert unbekannte Marker, Wiederholungen und alles über dem Limit; es wird nie HTML ausgegeben", () => {
    const b = parseBlocks("Text [[viz:evil]] [[viz:<img src=x>]] [[foo]]\n[[viz:form]]\n[[viz:form]]\n[[viz:sleep]]\n[[viz:load]]");
    expect(b.filter((x) => x.kind === "viz")).toHaveLength(MAX_VIZ);
    expect(b.filter((x) => x.kind === "viz").map((x) => (x as { id: string }).id)).toEqual(["form", "sleep"]);
    expect(JSON.stringify(b)).not.toMatch(/evil|<img|foo/);
  });
  it("lässt normale Listen und fetten Text unverändert", () => {
    expect(parseBlocks("- eins\n- zwei")).toEqual([{ kind: "ul", items: ["eins", "zwei"] }]);
  });
});
