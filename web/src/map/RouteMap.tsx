import * as maplibregl from "maplibre-gl";
import { useEffect, useRef, useState } from "react";
import { useColors } from "@/hooks/useColors";
import { fmtDistance, fmtFixed } from "@/lib/format";
import { t } from "@/lib/strings";
import type { CampaignSummary, PacketsGeoJSON } from "@/lib/types";
import { ringsGeoJSON } from "./rings";

maplibregl.setWorkerUrl(`${import.meta.env.BASE_URL}maplibre/maplibre-gl-worker.mjs`);

const OSM_TILES = ["https://tile.openstreetmap.org/{z}/{x}/{y}.png"];

export function RouteMap({
  campaign,
  packets,
  basemap,
  onRingStep,
}: {
  campaign: CampaignSummary;
  packets: PacketsGeoJSON;
  basemap: boolean;
  onRingStep?: (m: number) => void;
}) {
  const el = useRef<HTMLDivElement>(null);
  const mapRef = useRef<maplibregl.Map | null>(null);
  const [ready, setReady] = useState(false);
  const colors = useColors();
  const colorsRef = useRef(colors);
  colorsRef.current = colors;

  // Create the map once.
  useEffect(() => {
    if (!el.current) return;
    const c = colorsRef.current;
    const map = new maplibregl.Map({
      container: el.current,
      style: {
        version: 8,
        sources: {},
        layers: [{ id: "bg", type: "background", paint: { "background-color": c.surface } }],
      },
      center: [campaign.transmitter.lon, campaign.transmitter.lat],
      zoom: 11,
      attributionControl: { compact: true },
      dragRotate: false,
      pitchWithRotate: false,
    });
    map.addControl(new maplibregl.NavigationControl({ showCompass: false }), "top-right");
    map.addControl(new maplibregl.ScaleControl({ unit: "metric" }), "bottom-left");
    mapRef.current = map;

    map.on("load", () => {
      map.addSource("rings", { type: "geojson", data: { type: "FeatureCollection", features: [] } });
      map.addSource("packets", { type: "geojson", data: { type: "FeatureCollection", features: [] } });
      map.addLayer({
        id: "rings",
        type: "line",
        source: "rings",
        paint: { "line-color": c.axis, "line-width": 1, "line-opacity": 0.8 },
      });
      map.addLayer({
        id: "received",
        type: "circle",
        source: "packets",
        filter: ["==", ["get", "received"], true],
        paint: {
          "circle-radius": ["interpolate", ["linear"], ["zoom"], 8, 2.5, 15, 4.5],
          "circle-color": c.series[0] ?? c.accent,
          // Points are metres apart: a ring would paint over the neighbours. Show it only
          // once the points separate on screen.
          "circle-stroke-color": c.surface,
          "circle-stroke-width": ["interpolate", ["linear"], ["zoom"], 13, 0, 16, 1.5],
          "circle-opacity": 0.85,
        },
      });
      map.addLayer({
        id: "lost",
        type: "circle",
        source: "packets",
        filter: ["==", ["get", "received"], false],
        paint: {
          "circle-radius": ["interpolate", ["linear"], ["zoom"], 8, 3, 15, 5],
          "circle-color": "rgba(0,0,0,0)",
          "circle-stroke-color": c.lost,
          "circle-stroke-width": 1.5,
        },
      });

      const popup = new maplibregl.Popup({ closeButton: false, offset: 10, maxWidth: "220px" });
      const show = (e: maplibregl.MapLayerMouseEvent) => {
        const f = e.features?.[0];
        if (!f || f.geometry.type !== "Point") return;
        map.getCanvas().style.cursor = "pointer";
        const p = f.properties as Record<string, unknown>;
        const box = document.createElement("div");
        const head = document.createElement("div");
        head.style.fontWeight = "600";
        head.textContent = `#${p.seq} · SF${p.sf} · ${p.received ? t.map.received : t.map.lost}`;
        const body = document.createElement("div");
        body.style.color = "var(--ink-2)";
        const dist = typeof p.distance_m === "number" ? fmtDistance(p.distance_m) : "—";
        const snr = typeof p.snr_db === "number" ? ` · SNR ${fmtFixed(p.snr_db, 1)} dB` : "";
        body.textContent = dist + snr;
        box.append(head, body);
        popup.setLngLat(f.geometry.coordinates as [number, number]).setDOMContent(box).addTo(map);
      };
      const hide = () => {
        map.getCanvas().style.cursor = "";
        popup.remove();
      };
      for (const layer of ["received", "lost"] as const) {
        map.on("mousemove", layer, show);
        map.on("mouseleave", layer, hide);
      }
      setReady(true);
    });

    // Transmitter marker (built with DOM APIs; nothing from the data is parsed as HTML).
    const mark = document.createElement("div");
    mark.title = t.map.transmitter;
    mark.style.cssText =
      "width:18px;height:18px;border-radius:50%;background:var(--ink);border:3px solid var(--surface);box-shadow:0 0 0 1.5px var(--ink)";
    const marker = new maplibregl.Marker({ element: mark })
      .setLngLat([campaign.transmitter.lon, campaign.transmitter.lat])
      .addTo(map);

    return () => {
      marker.remove();
      map.remove();
      mapRef.current = null;
      setReady(false);
    };
  }, [campaign.transmitter.lat, campaign.transmitter.lon]);

  // Data and view.
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !ready) return;
    (map.getSource("packets") as maplibregl.GeoJSONSource).setData(packets as never);
    const tx = campaign.transmitter;
    const rings = ringsGeoJSON(tx.lat, tx.lon, campaign.max_distance_m ?? 1000);
    (map.getSource("rings") as maplibregl.GeoJSONSource).setData({
      type: "FeatureCollection",
      features: rings.features,
    } as never);
    onRingStep?.(rings.stepM);

    const b = new maplibregl.LngLatBounds([tx.lon, tx.lat], [tx.lon, tx.lat]);
    for (const f of packets.features) b.extend(f.geometry.coordinates);
    map.fitBounds(b, { padding: 56, duration: 0, maxZoom: 16 });
  }, [packets, campaign, ready, onRingStep]);

  // Theme.
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !ready) return;
    map.setPaintProperty("bg", "background-color", colors.surface);
    map.setPaintProperty("rings", "line-color", colors.axis);
    map.setPaintProperty("received", "circle-color", colors.series[0] ?? colors.accent);
    map.setPaintProperty("received", "circle-stroke-color", colors.surface);
    map.setPaintProperty("lost", "circle-stroke-color", colors.lost);
  }, [colors, ready]);

  // Optional basemap: off by default because it asks a third party for tiles of the area.
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !ready) return;
    const has = !!map.getLayer("osm");
    if (basemap && !has) {
      map.addSource("osm", {
        type: "raster",
        tiles: OSM_TILES,
        tileSize: 256,
        maxzoom: 19,
        attribution: "© OpenStreetMap contributors",
      });
      map.addLayer({ id: "osm", type: "raster", source: "osm", paint: { "raster-opacity": 0.9 } }, "rings");
    } else if (!basemap && has) {
      map.removeLayer("osm");
      map.removeSource("osm");
    }
  }, [basemap, ready]);

  return <div ref={el} className="h-full w-full" aria-label={t.map.title} role="application" />;
}
