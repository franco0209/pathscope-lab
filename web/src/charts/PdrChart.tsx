import { useMemo } from "react";
import { type Colors, useColors } from "@/hooks/useColors";
import { fmtDistance, fmtInt, fmtKm, fmtPct } from "@/lib/format";
import { sfColor } from "@/lib/palette";
import { t } from "@/lib/strings";
import type { PdrBin, PdrResponse } from "@/lib/types";
import { axisBase, gridBase, tipRow, tipTitle, tooltipBase } from "./common";
import { EChart, type EOption } from "./EChart";

function bySf(bins: PdrBin[]): Map<number, PdrBin[]> {
  const m = new Map<number, PdrBin[]>();
  for (const b of bins) {
    const k = b.sf ?? 0;
    m.set(k, [...(m.get(k) ?? []), b]);
  }
  return m;
}

function buildOption(data: PdrResponse, c: Colors): EOption {
  const groups = bySf(data.bins);
  const sfs = [...groups.keys()].sort((a, b) => a - b);
  const series: object[] = [];

  for (const sf of sfs) {
    const rows = groups.get(sf) ?? [];
    const color = sfColor(sf);
    // Confidence band: a wash (~12 %) behind the line, drawn as one polygon.
    series.push({
      type: "custom",
      silent: true,
      z: 1,
      tooltip: { show: false },
      data: [0],
      renderItem: (_: unknown, api: { coord: (v: number[]) => number[] }) => {
        const up = rows.map((r) => api.coord([r.d_mid_m, r.pdr_high]));
        const down = rows.map((r) => api.coord([r.d_mid_m, r.pdr_low])).reverse();
        return {
          type: "polygon",
          shape: { points: [...up, ...down] },
          style: { fill: color, opacity: 0.12 },
        };
      },
    });
    series.push({
      name: `SF${sf}`,
      type: "line",
      z: 3,
      data: rows.map((r) => [r.d_mid_m, r.pdr]),
      showSymbol: true,
      symbol: "circle",
      symbolSize: 8,
      lineStyle: { width: 2, color, cap: "round", join: "round" },
      itemStyle: { color, borderColor: c.surface, borderWidth: 2 }, // surface ring
      emphasis: { focus: "none", scale: 1.25 },
    });
  }

  // Threshold reference as a hairline on the first line series.
  const firstLine = series.find((s) => (s as { type: string }).type === "line") as
    | Record<string, unknown>
    | undefined;
  if (firstLine) {
    firstLine.markLine = {
      silent: true,
      symbol: "none",
      lineStyle: { color: c.axis, width: 1, type: "solid" },
      label: {
        formatter: fmtPct(data.threshold),
        color: c.ink2,
        fontSize: 12,
        position: "insideEndTop",
      },
      data: [{ yAxis: data.threshold }],
    };
  }

  const maxX = Math.max(...data.bins.map((b) => b.bin_end_m), 1);
  return {
    animation: false,
    grid: { ...gridBase, top: 12, bottom: 30 },
    xAxis: {
      type: "value",
      min: 0,
      max: maxX,
      name: t.pdr.distance,
      nameLocation: "middle",
      nameGap: 30,
      ...axisBase(c),
      axisLabel: { ...axisBase(c).axisLabel, formatter: (v: number) => fmtKm(v) },
      splitLine: { show: false },
    },
    yAxis: {
      type: "value",
      min: 0,
      max: 1,
      interval: 0.25,
      ...axisBase(c),
      axisLine: { show: false },
      axisLabel: { ...axisBase(c).axisLabel, formatter: (v: number) => `${Math.round(v * 100)} %` },
    },
    tooltip: {
      ...tooltipBase(c),
      trigger: "axis",
      axisPointer: { type: "line", snap: true, lineStyle: { color: c.axis, width: 1, type: "solid" } },
      formatter: (params: { axisValue?: number }[] | { axisValue?: number }) => {
        const x = Array.isArray(params) ? params[0]?.axisValue : params.axisValue;
        if (x === undefined) return "";
        let html = "";
        let shownDist = "";
        for (const sf of sfs) {
          const rows = groups.get(sf) ?? [];
          const nearest = rows.reduce((a, b) =>
            Math.abs(b.d_mid_m - x) < Math.abs(a.d_mid_m - x) ? b : a,
          );
          shownDist = `${fmtDistance(nearest.bin_start_m)} – ${fmtDistance(nearest.bin_end_m)}`;
          html += tipRow(
            c,
            sfColor(sf),
            `${fmtPct(nearest.pdr, 1)}`,
            `SF${sf} · ${fmtInt(nearest.n_received)}/${fmtInt(nearest.n_sent)}`,
          );
        }
        return tipTitle(c, shownDist) + html;
      },
    },
    series,
  };
}

export function PdrChart({ data, dimmed }: { data: PdrResponse; dimmed?: boolean }) {
  const colors = useColors();
  const option = useMemo(() => buildOption(data, colors), [data, colors]);
  return <EChart option={option} height={340} dimmed={dimmed} label={t.pdr.title} />;
}

export function PdrLegend({ sfs }: { sfs: number[] }) {
  return (
    <ul className="flex flex-wrap items-center gap-x-5 gap-y-1 px-5 pb-1 text-[12.5px] text-ink-2">
      {sfs.map((sf) => (
        <li key={sf} className="flex items-center gap-2">
          <span className="inline-block h-0 w-4 border-t-2" style={{ borderColor: sfColor(sf) }} />
          SF{sf}
        </li>
      ))}
    </ul>
  );
}
