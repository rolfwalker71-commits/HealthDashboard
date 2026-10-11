import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";
import { VitePWA } from "vite-plugin-pwa";

export default defineConfig({
  // Zeitpunkt des Builds: zeigt in den Einstellungen, welche Version im Browser läuft (Service-Worker-Cache).
  define: { __APP_BUILD__: JSON.stringify(new Date().toISOString()) },
  plugins: [
    react(),
    tailwindcss(),
    VitePWA({
      // Der Benutzer entscheidet, wann ein Update aktiviert wird (Update-Erkennung im UI).
      registerType: "prompt",
      includeAssets: ["apple-touch-icon.png", "icon.svg"],
      manifest: {
        name: "Health Analytics",
        short_name: "Health",
        description: "Persönliche Gesundheitsdaten – selbst gehostet",
        lang: "de-CH",
        start_url: "/",
        scope: "/",
        display: "standalone",
        orientation: "any",
        background_color: "#0b1220",
        theme_color: "#0f766e",
        icons: [
          { src: "icon-192.png", sizes: "192x192", type: "image/png" },
          { src: "icon-512.png", sizes: "512x512", type: "image/png" },
          { src: "icon-512.png", sizes: "512x512", type: "image/png", purpose: "maskable" },
        ],
      },
      // Eigener Service Worker (src/sw.ts): Precache der App-Shell wie bisher, zusätzlich Web-Push.
      strategies: "injectManifest",
      srcDir: "src",
      filename: "sw.ts",
      injectManifest: {
        // Nur statische Ressourcen (App-Shell) cachen. Nie /api: Gesundheitsdaten gehören nicht in den Browser-Cache.
        globPatterns: ["**/*.{js,css,html,svg,png,woff2}"],
        maximumFileSizeToCacheInBytes: 3 * 1024 * 1024,
      },
    }),
  ],
  // MapLibre lädt seinen Web-Worker über eine relative URL; das vorgebündelte Modul würde diese Auflösung brechen.
  optimizeDeps: { exclude: ["maplibre-gl"] },
  server: { proxy: { "/api": "http://localhost:8000" } },
  build: { chunkSizeWarningLimit: 1200 },
  test: {
    environment: "jsdom",
    globals: true,
    setupFiles: ["./src/test/setup.ts"],
    include: ["src/**/*.test.{ts,tsx}"],
  },
});
