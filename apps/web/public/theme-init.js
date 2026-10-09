// Verhindert das Aufblitzen im falschen Farbschema. Als eigene Datei, damit die strenge Content-Security-Policy
// (kein Inline-Skript) eingehalten wird.
try {
  var t = localStorage.getItem("hd.theme") || "system";
  var dark = t === "dark" || (t === "system" && matchMedia("(prefers-color-scheme: dark)").matches);
  document.documentElement.classList.toggle("dark", dark);
} catch (e) {}
