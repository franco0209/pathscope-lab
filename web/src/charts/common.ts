import type { Colors } from "@/hooks/useColors";

/** Quiet chrome shared by every chart: hairline solid grid, recessive axes, text in ink tokens. */
export function axisBase(c: Colors) {
  return {
    axisLine: { lineStyle: { color: c.axis, width: 1 } },
    axisTick: { show: false },
    axisLabel: { color: c.ink2, fontSize: 12, margin: 10 },
    splitLine: { lineStyle: { color: c.grid, width: 1, type: "solid" as const } },
    nameTextStyle: { color: c.ink2, fontSize: 12 },
  };
}

export const gridBase = { left: 12, right: 24, top: 16, bottom: 8, containLabel: true };

const esc = (s: string) =>
  s.replace(/[&<>"']/g, (ch) => `&#${ch.charCodeAt(0)};`);

/** Tooltip chrome. Rows are built by the caller from numbers and escaped text. */
export function tooltipBase(c: Colors) {
  return {
    backgroundColor: c.surface,
    borderColor: c.grid,
    borderWidth: 1,
    padding: [8, 10],
    textStyle: { color: c.ink, fontSize: 12 },
    extraCssText: "border-radius:10px;box-shadow:0 4px 16px rgba(0,0,0,.12);",
  };
}

/** One tooltip row: a short line key in the series color, the value strong, the name secondary. */
export function tipRow(c: Colors, color: string, value: string, name: string, dashed = false) {
  const key = dashed
    ? `border-top:2px dashed ${color}`
    : `border-top:2px solid ${color}`;
  return (
    `<div style="display:flex;align-items:center;gap:8px;margin-top:3px">` +
    `<span style="display:inline-block;width:12px;height:0;${key}"></span>` +
    `<b style="color:${c.ink};font-variant-numeric:tabular-nums">${esc(value)}</b>` +
    `<span style="color:${c.ink2}">${esc(name)}</span></div>`
  );
}

export const tipTitle = (c: Colors, text: string) =>
  `<div style="color:${c.ink2};font-size:12px">${esc(text)}</div>`;
