/** Distance rings around the transmitter, so the map has scale even without a basemap. */

const EARTH_M = 6_371_008.8;

/** 1, 2 or 5 times a power of ten, giving roughly 4 rings up to ``maxM``. */
export function ringStepM(maxM: number): number {
  if (!(maxM > 0)) return 1000;
  const raw = maxM / 4;
  const pow = 10 ** Math.floor(Math.log10(raw));
  const f = raw / pow;
  const nice = f < 1.5 ? 1 : f < 3.5 ? 2 : f < 7.5 ? 5 : 10;
  return nice * pow;
}

export function circle(lat: number, lon: number, radiusM: number, steps = 96): [number, number][] {
  const φ1 = (lat * Math.PI) / 180;
  const λ1 = (lon * Math.PI) / 180;
  const δ = radiusM / EARTH_M;
  const pts: [number, number][] = [];
  for (let i = 0; i <= steps; i++) {
    const θ = (i / steps) * 2 * Math.PI;
    const φ2 = Math.asin(Math.sin(φ1) * Math.cos(δ) + Math.cos(φ1) * Math.sin(δ) * Math.cos(θ));
    const λ2 =
      λ1 +
      Math.atan2(Math.sin(θ) * Math.sin(δ) * Math.cos(φ1), Math.cos(δ) - Math.sin(φ1) * Math.sin(φ2));
    pts.push([(λ2 * 180) / Math.PI, (φ2 * 180) / Math.PI]);
  }
  return pts;
}

export function ringsGeoJSON(lat: number, lon: number, maxM: number) {
  const step = ringStepM(maxM);
  const features = [];
  for (let r = step; r <= maxM + step * 0.5; r += step) {
    features.push({
      type: "Feature" as const,
      properties: { radius_m: r },
      geometry: { type: "LineString" as const, coordinates: circle(lat, lon, r) },
    });
  }
  return { type: "FeatureCollection" as const, features, stepM: step };
}
