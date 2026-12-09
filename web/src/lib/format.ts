const nf = (d: number) =>
  new Intl.NumberFormat("es-PE", { maximumFractionDigits: d, minimumFractionDigits: d });

export const fmtInt = (n: number) => new Intl.NumberFormat("es-PE").format(Math.round(n));
export const fmtFixed = (n: number, d = 1) => nf(d).format(n);
export const fmtPct = (x: number, d = 0) => `${nf(d).format(x * 100)} %`;

/** Meters under 1 km, kilometers above, always with a unit. */
export function fmtDistance(m: number): string {
  return m < 1000 ? `${fmtInt(m)} m` : `${fmtFixed(m / 1000, m < 10000 ? 2 : 1)} km`;
}

/** Axis ticks in km, one style per axis. */
export const fmtKm = (m: number) => fmtFixed(m / 1000, m % 1000 === 0 ? 0 : 1);

/** Log-axis ticks in km: 0.01, 0.1, 1, 10 (no repeated labels). */
export const fmtKmLog = (m: number) =>
  new Intl.NumberFormat("es-PE", { maximumFractionDigits: 3 }).format(m / 1000);
