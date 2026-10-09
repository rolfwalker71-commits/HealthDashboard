// MapKit JS (Apple Karten) wird erst bei Bedarf von Apple geladen. Apple sieht dabei den Kartenausschnitt.
// eslint-disable-next-line @typescript-eslint/no-explicit-any
export type MapKit = any;
const SRC = "https://cdn.apple-mapkit.com/mk/5.x.x/mapkit.js";
let loading: Promise<MapKit> | null = null;

export function loadMapKit(timeoutMs = 10_000): Promise<MapKit> {
  const w = window as unknown as { mapkit?: MapKit };
  if (w.mapkit) return Promise.resolve(w.mapkit);
  loading ??= new Promise<MapKit>((resolve, reject) => {
    const s = document.createElement("script");
    s.src = SRC; s.async = true; s.crossOrigin = "anonymous";
    const timer = setTimeout(() => { loading = null; reject(new Error("MapKit JS: Zeitüberschreitung")); }, timeoutMs);
    s.onload = () => { clearTimeout(timer); w.mapkit ? resolve(w.mapkit) : reject(new Error("MapKit JS fehlt")); };
    s.onerror = () => { clearTimeout(timer); loading = null; s.remove(); reject(new Error("MapKit JS konnte nicht geladen werden")); };
    document.head.appendChild(s);
  });
  return loading;
}

let initialized = false;
export function initMapKit(mapkit: MapKit, getToken: () => Promise<string>, onError: () => void): void {
  if (!initialized) {
    mapkit.init({ authorizationCallback: (done: (t: string) => void) => { getToken().then(done).catch(onError); }, language: document.documentElement.lang || "de" });
    initialized = true;
  }
  mapkit.addEventListener("error", onError);
}
