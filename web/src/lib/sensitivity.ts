/** Typical SX126x sensitivities at 125 kHz, the same table the Python package falls back to.
 *  NOT verified against the datasheet; shown to the user as a starting point only. */
export const TYPICAL_SENSITIVITY_125KHZ: Record<number, number> = {
  7: -123,
  8: -126,
  9: -129,
  10: -132,
  11: -134.5,
  12: -137,
};

export type Sensitivity = Record<number, number> | null;

export const sensKey = (s: Sensitivity): string =>
  s ? Object.entries(s).sort().map(([k, v]) => `${k}:${v}`).join(",") : "default";

export function validSensitivity(draft: Record<number, string>, sfs: number[]): Sensitivity | "invalid" {
  const out: Record<number, number> = {};
  for (const sf of sfs) {
    const v = Number(draft[sf]?.replace(",", "."));
    if (!Number.isFinite(v) || draft[sf] === "" || v > 0 || v < -170) return "invalid";
    out[sf] = v;
  }
  return out;
}
