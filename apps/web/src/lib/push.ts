import { api } from "./api";

export interface PushEnv { ios: boolean; standalone: boolean; hasServiceWorker: boolean; hasPush: boolean; hasNotification: boolean }
export type PushAvailability = "ok" | "ios-install" | "unsupported";

export const isIos = (ua = navigator.userAgent, platform = navigator.platform, touchPoints = navigator.maxTouchPoints): boolean =>
  /iPad|iPhone|iPod/.test(ua) || (platform === "MacIntel" && touchPoints > 1); // iPadOS meldet sich als Mac

export const isStandalone = (): boolean =>
  (typeof matchMedia === "function" && matchMedia("(display-mode: standalone)").matches) || (navigator as { standalone?: boolean }).standalone === true;

export function readPushEnv(): PushEnv {
  return {
    ios: isIos(), standalone: isStandalone(), hasServiceWorker: "serviceWorker" in navigator,
    hasPush: typeof window !== "undefined" && "PushManager" in window, hasNotification: typeof window !== "undefined" && "Notification" in window,
  };
}

/** Web Push auf iOS/iPadOS gibt es nur für Web-Apps auf dem Home-Bildschirm; im normalen Safari-Tab fehlt die Schnittstelle. */
export function pushAvailability(env: PushEnv): PushAvailability {
  if (env.ios && !env.standalone) return "ios-install";
  return env.hasServiceWorker && env.hasPush && env.hasNotification ? "ok" : "unsupported";
}

/** Der öffentliche VAPID-Schlüssel kommt base64url-kodiert; der Browser erwartet Bytes. */
export function urlBase64ToUint8Array(b64: string): Uint8Array<ArrayBuffer> {
  const padded = (b64 + "=".repeat((4 - (b64.length % 4)) % 4)).replace(/-/g, "+").replace(/_/g, "/");
  const raw = atob(padded);
  const out = new Uint8Array(new ArrayBuffer(raw.length));
  for (let i = 0; i < raw.length; i++) out[i] = raw.charCodeAt(i);
  return out;
}

export class PushError extends Error {
  constructor(public code: "denied" | "unsupported" | "noServiceWorker" | "failed") { super(code); }
}

async function registration(): Promise<ServiceWorkerRegistration> {
  const timeout = new Promise<never>((_, rej) => setTimeout(() => rej(new PushError("noServiceWorker")), 8000));
  return Promise.race([navigator.serviceWorker.ready, timeout]);
}

export async function currentSubscription(): Promise<PushSubscription | null> {
  if (pushAvailability(readPushEnv()) !== "ok") return null;
  try { return await (await registration()).pushManager.getSubscription(); } catch { return null; }
}

/** Fragt die Erlaubnis an (nur nach Nutzeraktion aufrufen!), abonniert und meldet das Abo dem Server. */
export async function enablePush(): Promise<void> {
  if (pushAvailability(readPushEnv()) !== "ok") throw new PushError("unsupported");
  const permission = Notification.permission === "default" ? await Notification.requestPermission() : Notification.permission;
  if (permission !== "granted") throw new PushError("denied");
  const reg = await registration();
  const { public_key } = await api<{ public_key: string }>("/push/vapid-public-key");
  let sub = await reg.pushManager.getSubscription();
  sub ??= await reg.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: urlBase64ToUint8Array(public_key) });
  const json = sub.toJSON();
  if (!json.endpoint || !json.keys?.p256dh || !json.keys.auth) throw new PushError("failed");
  await api("/push/subscribe", { body: { endpoint: json.endpoint, keys: { p256dh: json.keys.p256dh, auth: json.keys.auth }, user_agent: navigator.userAgent.slice(0, 250) } });
}

export async function disablePush(): Promise<void> {
  const sub = await currentSubscription();
  if (!sub) return;
  const endpoint = sub.endpoint;
  await sub.unsubscribe();
  await api("/push/subscribe", { method: "DELETE", body: { endpoint } });
}

/** Schlüssel der Übersetzung für einen Fehler beim Aktivieren. */
export function pushErrorKey(e: unknown): string {
  return e instanceof PushError ? `push.error.${e.code}` : "push.error.failed";
}
