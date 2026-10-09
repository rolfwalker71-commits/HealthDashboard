import { useEffect, useRef } from "react";
import { useTranslation } from "react-i18next";
import { api } from "../lib/api";
import { initMapKit, loadMapKit, type MapKit } from "../lib/mapkit";
import type { RouteData } from "../lib/types";

/** Routenkarte mit Apple Karten (MapKit JS). Bei jedem Fehler wird `onFail` gerufen (Rückfall auf MapLibre). */
export function AppleRouteMap({ route, cursor, height = 320, extra, onFail }: {
  route: RouteData; cursor?: number | null; height?: number; extra?: { coordinates: [number, number][]; color: string }[]; onFail: () => void;
}) {
  const { t } = useTranslation();
  const el = useRef<HTMLDivElement>(null);
  const state = useRef<{ mapkit: MapKit; map: MapKit; cursor: MapKit | null } | null>(null);

  useEffect(() => {
    let dead = false;
    let map: MapKit = null;
    (async () => {
      try {
        const mapkit = await loadMapKit();
        if (dead || !el.current) return;
        initMapKit(mapkit, async () => (await api<{ token: string }>("/config/mapkit-token")).token, () => { if (!dead) onFail(); });
        map = new mapkit.Map(el.current, {
          colorScheme: document.documentElement.classList.contains("dark") ? mapkit.Map.ColorSchemes.Dark : mapkit.Map.ColorSchemes.Light,
          showsCompass: mapkit.FeatureVisibility.Hidden, isRotationEnabled: false,
        });
        const coord = ([lon, lat]: [number, number]) => new mapkit.Coordinate(lat, lon);
        const line = (c: [number, number][], color: string) => new mapkit.PolylineOverlay(c.map(coord), {
          style: new mapkit.Style({ lineWidth: 5, strokeColor: color, lineJoin: "round", lineCap: "round" }),
        });
        const overlays = [line(route.coordinates, "#0d9488"), ...(extra ?? []).map((l) => line(l.coordinates, l.color))];
        overlays.forEach((o) => map.addOverlay(o));
        const items: MapKit[] = [...overlays];
        if (route.start) { const a = new mapkit.MarkerAnnotation(coord(route.start), { color: "#16a34a", glyphText: "S" }); map.addAnnotation(a); items.push(a); }
        if (route.end) { const a = new mapkit.MarkerAnnotation(coord(route.end), { color: "#dc2626", glyphText: "Z" }); map.addAnnotation(a); items.push(a); }
        map.showItems(items, { padding: new mapkit.Padding(40, 40, 40, 40), animate: false });
        state.current = { mapkit, map, cursor: null };
      } catch {
        if (!dead) onFail();
      }
    })();
    return () => { dead = true; try { map?.destroy(); } catch { /* bereits entfernt */ } state.current = null; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [route]);

  useEffect(() => {
    const s = state.current;
    if (!s) return;
    if (s.cursor) { s.map.removeAnnotation(s.cursor); s.cursor = null; }
    const p = cursor != null ? route.profile[cursor] : null;
    if (p) { s.cursor = new s.mapkit.MarkerAnnotation(new s.mapkit.Coordinate(p.lat, p.lon), { color: "#2563eb", glyphText: "•" }); s.map.addAnnotation(s.cursor); }
  }, [cursor, route]);

  return <div ref={el} role="region" aria-label={t("map.label")} data-map="apple" className="overflow-hidden rounded-xl" style={{ height }} />;
}
