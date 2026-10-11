import { cleanForSpeech, pickVoice, splitForSpeech } from "./speech";

describe("Sprachausgabe: Text", () => {
  it("entfernt Markdown, Marker und Webadressen und schreibt Einheiten aus", () => {
    const s = cleanForSpeech("**Dein Ruhepuls** liegt bei 56 /min, das sind 12’345 Schritte (42 %). [[viz:form]]\n- Schlaf zuerst\n- Mehr gehen\nMehr: https://example.org/x", "de");
    expect(s).toBe("Dein Ruhepuls liegt bei 56 pro Minute, das sind 12345 Schritte (42 Prozent). Schlaf zuerst. Mehr gehen. Mehr:");
    expect(s).not.toMatch(/\*|\[\[|https|’/);
  });
  it("kennt die englische Ausgabe", () => {
    expect(cleanForSpeech("HR 56 /min, 40 %", "en")).toBe("HR 56 per minute, 40 percent");
  });
  it("teilt lange Texte in kurze Stücke, ohne Wörter zu zerschneiden", () => {
    const sentence = "Das ist ein Satz mit einigen Wörtern, der ziemlich lang wird und deshalb irgendwann geteilt werden muss";
    const parts = splitForSpeech(Array(6).fill(sentence + ".").join(" "), 120);
    expect(parts.length).toBeGreaterThan(5);
    expect(parts.every((p) => p.length <= 130)).toBe(true);
    expect(parts.join(" ")).toBe(Array(6).fill(sentence + ".").join(" ").replace(/\s+/g, " "));
    expect(splitForSpeech("")).toEqual([]);
    expect(splitForSpeech("Kurz. Und knapp.")).toEqual(["Kurz. Und knapp."]);
  });
  it("wählt die passende Stimme (Region und Qualität), sonst keine", () => {
    const v = [{ lang: "en-US", name: "Alex" }, { lang: "de-DE", name: "Anna" }, { lang: "de-CH", name: "Sandy" }, { lang: "de_DE", name: "Anna (Premium)" }];
    expect(pickVoice(v, "de")).toEqual({ lang: "de-CH", name: "Sandy" });
    expect(pickVoice(v.filter((x) => x.lang !== "de-CH"), "de")).toEqual({ lang: "de_DE", name: "Anna (Premium)" });
    expect(pickVoice(v, "en")).toEqual({ lang: "en-US", name: "Alex" });
    expect(pickVoice([{ lang: "fr-FR", name: "Amélie" }], "de")).toBeNull();
  });
});
