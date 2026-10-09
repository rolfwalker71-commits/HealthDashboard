import i18n from "i18next";
import { initReactI18next } from "react-i18next";
import { loadResources } from "./resources";

const stored = (() => { try { return localStorage.getItem("hd.lang"); } catch { return null; } })();
const system = navigator.language?.toLowerCase().startsWith("de") ? "de" : "en";

void i18n.use(initReactI18next).init({
  resources: { de: { translation: loadResources("de") }, en: { translation: loadResources("en") } },
  lng: stored === "de" || stored === "en" ? stored : system,
  fallbackLng: "de",
  interpolation: { escapeValue: false },
});

export function setLanguage(lang: "de" | "en" | "system") {
  try { lang === "system" ? localStorage.removeItem("hd.lang") : localStorage.setItem("hd.lang", lang); } catch { /* privater Modus */ }
  void i18n.changeLanguage(lang === "system" ? system : lang);
  document.documentElement.lang = (lang === "system" ? system : lang) === "de" ? "de-CH" : "en";
}
export const currentLang = (): "de" | "en" => (i18n.language?.startsWith("de") ? "de" : "en");
export default i18n;
