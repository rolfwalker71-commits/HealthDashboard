// Eigener Service Worker: Precache der App-Shell (nur statische Dateien) und Web-Push.
// Antworten der API werden nie zwischengespeichert; /api ist von der Navigations-Ersatzseite ausgenommen.
import { cleanupOutdatedCaches, createHandlerBoundToURL, precacheAndRoute } from "workbox-precaching";
import { NavigationRoute, registerRoute } from "workbox-routing";
import { parsePushPayload, pushTarget } from "./lib/pushTarget";

interface SwEvent extends Event { waitUntil(p: Promise<unknown>): void }
interface PushEv extends SwEvent { data: { json(): unknown } | null }
interface ClickEv extends SwEvent { notification: Notification }
interface WinClient { url: string; focus(): Promise<unknown>; navigate?(url: string): Promise<unknown> }
interface Scope {
  location: Location;
  registration: { showNotification(title: string, options?: NotificationOptions): Promise<void> };
  clients: { matchAll(o: { type: "window"; includeUncontrolled: boolean }): Promise<WinClient[]>; openWindow(url: string): Promise<unknown> };
  skipWaiting(): Promise<void>;
  addEventListener(type: string, fn: (e: never) => void): void;
}
const sw = self as unknown as Scope;

// Der Build ersetzt «self.__WB_MANIFEST» durch die Liste der statischen Dateien.
precacheAndRoute((self as unknown as { __WB_MANIFEST: { url: string; revision: string | null }[] }).__WB_MANIFEST);
cleanupOutdatedCaches();
registerRoute(new NavigationRoute(createHandlerBoundToURL("/index.html"), { denylist: [/^\/api\//] }));

// Update erst nach Bestätigung im UI (registerType «prompt»)
sw.addEventListener("message", ((e: MessageEvent) => { if (e.data?.type === "SKIP_WAITING") void sw.skipWaiting(); }) as (e: never) => void);

sw.addEventListener("push", ((event: PushEv) => {
  let payload = parsePushPayload(null);
  try { payload = parsePushPayload(event.data?.json()); } catch { /* ungültige Nutzlast: neutrale Standardmeldung */ }
  event.waitUntil(sw.registration.showNotification(payload.title, {
    body: payload.body, tag: payload.tag, icon: "/icon-192.png", badge: "/icon-192.png", data: { url: payload.url },
  }));
}) as (e: never) => void);

sw.addEventListener("notificationclick", ((event: ClickEv) => {
  event.notification.close();
  const target = new URL(pushTarget((event.notification.data as { url?: unknown } | null)?.url), sw.location.origin).href;
  event.waitUntil((async () => {
    const wins = await sw.clients.matchAll({ type: "window", includeUncontrolled: true });
    const open = wins.find((w) => new URL(w.url).origin === sw.location.origin);
    if (open) { await open.focus(); if (open.navigate) await open.navigate(target); return; }
    await sw.clients.openWindow(target);
  })());
}) as (e: never) => void);
