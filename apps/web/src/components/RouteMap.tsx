import * as maplibregl from "maplibre-gl";
import type { Map as MlMap, Marker } from "maplibre-gl";
import "maplibre-gl/dist/maplibre-gl.css";
import { useEffect, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { useAppConfig } from "../lib/queries";
import { AppleRouteMap } from "./AppleRouteMap";
import type { RouteData } from "../lib/types";

/** Kartenansicht einer Route (MapLibre). Ohne WebGL oder ohne Kacheln wird die Strecke trotzdem gezeichnet bzw. ein Hinweis gezeigt. */
type Props = { route: RouteData; cursor?: number | null; height?: number; extra?: { coordinates: [number, number][]; color: string }[] };

/** Wählt den Kartenanbieter laut Serverkonfiguration: Apple Karten (MapKit JS), sonst OpenStreetMap-Kacheln über MapLibre.
 *  Schlägt Apple Karten fehl (Skript, Token, Netz), fällt die Ansicht automatisch auf MapLibre zurück. */
export function RouteMap(props: Props) {
  const cfg = useAppConfig();
  const [appleFailed, setAppleFailed] = useState(false);
  if (cfg.isPending) return <div style={{ height: props.height ?? 320 }} />;
  if (cfg.data?.map.provider === "apple" && !appleFailed) return <AppleRouteMap {...props} onFail={() => setAppleFailed(true)} />;
  return <MapLibreRouteMap {...props} />;
}

function MapLibreRouteMap({ route, cursor, height = 320, extra }: Props) {
  const { t } = useTranslation();
  const cfg = useAppConfig();
  const el = useRef<HTMLDivElement>(null);
  const map = useRef<MlMap | null>(null);
  const marker = useRef<Marker | null>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    if (!el.current || cfg.isPending || !route.bounds) return;
    const tiles = cfg.data?.map.tiles ?? [];
    let m: MlMap;
    try {
      m = new maplibregl.Map({
        container: el.current,
        style: {
          version: 8,
          sources: tiles.length ? { osm: { type: "raster", tiles, tileSize: 256, attribution: cfg.data?.map.attribution } } : {},
          layers: [
            { id: "bg", type: "background", paint: { "background-color": document.documentElement.classList.contains("dark") ? "#0b1220" : "#e9eef2" } },
            ...(tiles.length ? [{ id: "osm", type: "raster" as const, source: "osm" }] : []),
          ],
        },
        bounds: route.bounds, fitBoundsOptions: { padding: 32 }, attributionControl: { compact: true }, cooperativeGestures: true,
      });
    } catch {
      setFailed(true);
      return;
    }
    map.current = m;
    m.addControl(new maplibregl.NavigationControl({ showCompass: false }), "top-right");
    m.on("load", () => {
      const lines = [{ coordinates: route.coordinates, color: "#0d9488" }, ...(extra ?? [])];
      lines.forEach((l, i) => {
        m.addSource(`r${i}`, { type: "geojson", data: { type: "Feature", properties: {}, geometry: { type: "LineString", coordinates: l.coordinates } } });
        m.addLayer({ id: `r${i}-casing`, type: "line", source: `r${i}`, paint: { "line-color": "#fff", "line-width": 7, "line-opacity": 0.8 }, layout: { "line-cap": "round", "line-join": "round" } });
        m.addLayer({ id: `r${i}`, type: "line", source: `r${i}`, paint: { "line-color": l.color, "line-width": 4 }, layout: { "line-cap": "round", "line-join": "round" } });
      });
      if (route.start) new maplibregl.Marker({ color: "#16a34a" }).setLngLat(route.start).addTo(m);
      if (route.end) new maplibregl.Marker({ color: "#dc2626" }).setLngLat(route.end).addTo(m);
    });
    m.on("error", () => { /* Kachelfehler (z. B. offline) sind nicht kritisch */ });
    return () => { m.remove(); map.current = null; marker.current = null; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [route, cfg.isPending]);

  useEffect(() => {
    const m = map.current;
    if (!m) return;
    const p = cursor != null ? route.profile[cursor] : null;
    if (!p) { marker.current?.remove(); marker.current = null; return; }
    if (!marker.current) marker.current = new maplibregl.Marker({ color: "#2563eb", scale: 0.7 }).setLngLat([p.lon, p.lat]).addTo(m);
    else marker.current.setLngLat([p.lon, p.lat]);
  }, [cursor, route]);

  if (failed) return <div role="status" className="muted rounded-md border p-4 text-sm" style={{ borderColor: "var(--border)" }}>{t("map.unavailable")}</div>;
  return <div ref={el} role="region" aria-label={t("map.label")} className="overflow-hidden rounded-md" style={{ height }} />;
}
