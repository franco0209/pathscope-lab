/** Series color follows the entity, never its rank: a spreading factor keeps its hue whatever
 *  the other SFs on screen are. Slots 1-6 of the validated categorical palette. */
const SF_SLOT: Record<number, number> = { 7: 1, 8: 2, 9: 3, 10: 4, 11: 5, 12: 6 };

export const sfVar = (sf: number): string => `var(--series-${SF_SLOT[sf] ?? 1})`;

/** Read a CSS custom property as a concrete color (ECharts and MapLibre need real values). */
export function cssColor(name: string): string {
  return getComputedStyle(document.documentElement).getPropertyValue(name).trim();
}

export const sfColor = (sf: number): string => cssColor(`--series-${SF_SLOT[sf] ?? 1}`);
