/**
 * A free map.
 *
 * OpenStreetMap tiles through Leaflet, so there is no key, no billing
 * account and no card on file. Markers are drawn as HTML so no image
 * assets are needed either.
 */
import { divIcon, latLngBounds } from "leaflet";
import {
  MapContainer, Marker, Popup, TileLayer, Tooltip, useMap,
} from "react-leaflet";
import { useEffect } from "react";
import type { ReactNode } from "react";
import { usePalette } from "../lib/theme";
import type { Palette } from "../lib/theme";
import { useI18n } from "../lib/i18n";

export interface MapPoint {
  id: number | string;
  latitude: number | null;
  longitude: number | null;
  label: string;
  sub?: string;
  tone?: "leaf" | "tomato" | "saffron" | "slate" | "ink";
  popup?: ReactNode;
}

function pin(tone: string, palette: Palette, text?: string) {
  const tones: Record<string, string> = {
    leaf: palette.leaf, tomato: palette.tomato, saffron: palette.saffron,
    slate: palette.slate, ink: palette.shell,
  };
  const color = tones[tone] ?? palette.leaf;
  const ring = palette.paperCard;
  return divIcon({
    className: "",
    iconSize: [26, 26],
    iconAnchor: [13, 13],
    html: `<span style="display:flex;align-items:center;justify-content:center;
      width:26px;height:26px;border-radius:50%;background:${color};
      color:${ring};font:600 10px/1 Inter,sans-serif;
      border:2px solid ${ring};box-shadow:0 2px 6px rgba(0,0,0,.35)">
      ${text ?? ""}</span>`,
  });
}

/**
 * Frame every pin.
 *
 * A fixed zoom around the average position dropped markers off the edge as
 * soon as the shortlist spread across a city, so the view is fitted to the
 * points themselves. A single pin has no extent to fit, so it keeps the
 * requested zoom instead.
 */
/** Leaflet only measures its box on window resize. When the card around it
 *  grows or shrinks (a shortlist appearing, say), tell it to measure again. */
function TrackSize() {
  const map = useMap();
  useEffect(() => {
    const box = map.getContainer();
    const observer = new ResizeObserver(() => map.invalidateSize());
    observer.observe(box);
    return () => observer.disconnect();
  }, [map]);
  return null;
}

function FitBounds({ positions, zoom }: {
  positions: [number, number][];
  zoom: number;
}) {
  const map = useMap();
  const key = positions.map((pair) => pair.join()).join("|");

  useEffect(() => {
    if (!positions.length) return;
    if (positions.length === 1) {
      map.setView(positions[0], zoom);
      return;
    }
    map.fitBounds(latLngBounds(positions), { padding: [28, 28], maxZoom: 15 });
    // `key` stands in for the positions array, which is rebuilt every render.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [map, key, zoom]);

  return null;
}

export default function MapView({ points, center, zoom = 12, height = 260 }: {
  points: MapPoint[];
  center?: [number, number];
  zoom?: number;
  height?: number | string;
}) {
  const palette = usePalette();
  const { t } = useI18n();
  const usable = points.filter(
    (point): point is MapPoint & { latitude: number; longitude: number } =>
      typeof point.latitude === "number" && typeof point.longitude === "number",
  );

  const fallback: [number, number] = center ??
    (usable.length
      ? [
          usable.reduce((sum, point) => sum + point.latitude, 0) / usable.length,
          usable.reduce((sum, point) => sum + point.longitude, 0) / usable.length,
        ]
      : [18.5204, 73.8567]); // Pune, where the pilot is

  if (!usable.length) {
    return (
      <div
        className="flex items-center justify-center rounded-xl bg-paper-deep text-xs text-ink-muted"
        style={{ height }}
      >
        {t("map.noLocations")}
      </div>
    );
  }

  return (
    <div className="overflow-hidden rounded-xl border border-line/10" style={{ height }}>
      <MapContainer
        center={fallback}
        zoom={zoom}
        scrollWheelZoom={false}
        attributionControl
        style={{ height: "100%", width: "100%" }}
      >
        <TrackSize />
        <FitBounds
          positions={usable.map((point) => [point.latitude, point.longitude])}
          zoom={zoom}
        />
        <TileLayer
          url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
          attribution='&copy; OpenStreetMap contributors'
          maxZoom={18}
        />
        {usable.map((point, index) => (
          <Marker
            key={point.id}
            position={[point.latitude, point.longitude]}
            icon={pin(point.tone ?? "leaf", palette, point.tone === "ink" ? "" : String(index + 1))}
          >
            <Tooltip direction="top" offset={[0, -14]} opacity={1}>
              <span className="text-xs font-medium">{point.label}</span>
            </Tooltip>
            {(point.popup || point.sub) && (
              <Popup>
                <div className="text-xs">
                  <p className="font-semibold text-ink">{point.label}</p>
                  {point.sub && <p className="text-ink-muted">{point.sub}</p>}
                  {point.popup}
                </div>
              </Popup>
            )}
          </Marker>
        ))}
      </MapContainer>
    </div>
  );
}
