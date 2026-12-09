import { useMemo } from "react";
import { type Colors, useColors } from "@/hooks/useColors";
import { fmtDistance, fmtFixed, fmtKmLog } from "@/lib/format";
import { t } from "@/lib/strings";
import type { FitParams, PathLossResponse } from "@/lib/types";
import { axisBase, gridBase, tipRow, tipTitle, tooltipBase } from "./common";
import { EChart, type EOption } from "./EChart";

const curve = (fit: FitParams, d0: number, lo: number, hi: number) => {
  const pts: [number, number][] = [];
  const n = 40;
  for (let i = 0; i <= n; i++) {
    const d = lo * Math.pow(hi / lo, i / n);
    pts.push([d, fit.pl0_db + 10 * fit.n * Math.log10(d / d0)]);
  }
  return pts;
};

export interface FitOverlay {
  censored: FitParams;
  ols: FitParams;
  d0: number;
}

function buildOption(data: PathLossResponse, fit: FitOverlay | undefined, c: Colors): EOption {
  const rec = data.received.distance_m.map((d, i) => [d, data.received.path_loss_db[i]]);
  const lost = data.lost.distance_m.map((d, i) => [d, data.lost.max_path_loss_db[i]]);
  const all = [...data.received.distance_m, ...data.lost.distance_m];
  const lo = Math.max(Math.min(...all), 1);
  const hi = Math.max(...all);
  const ys = [...rec, ...lost].map((p) => p[1] as number);
  const series: object[] = [
    {
      name: t.pathLoss.received,
      type: "scatter",
      data: rec,
      symbolSize: 6,
      itemStyle: { color: c.series[0], opacity: 0.4 },
      emphasis: { itemStyle: { opacity: 1, borderColor: c.surface, borderWidth: 2 }, scale: 1.6 },
      large: false,
      z: 2,
    },
    {
      name: t.pathLoss.lost,
      type: "scatter",
      data: lost,
      symbolSize: 6,
      itemStyle: { color: "transparent", borderColor: c.lost, borderWidth: 1.25, opacity: 0.8 },
      emphasis: { scale: 1.6 },
      z: 3,
    },
  ];
  if (fit) {
    series.push(
      {
        name: t.pathLoss.censoredFit,
        type: "line",
        data: curve(fit.censored, fit.d0, lo, hi),
        showSymbol: false,
        silent: true,
        lineStyle: { width: 2, color: c.ink, cap: "round" },
        z: 4,
      },
      {
        name: t.pathLoss.olsFit,
        type: "line",
        data: curve(fit.ols, fit.d0, lo, hi),
        showSymbol: false,
        silent: true,
        lineStyle: { width: 2, color: c.ink2, type: [6, 5], cap: "round" },
        z: 4,
      },
    );
  }
  return {
    animation: false,
    grid: { ...gridBase, top: 34, bottom: 30 },
    xAxis: {
      type: "log",
      min: 10 ** Math.floor(Math.log10(lo)),
      max: 10 ** Math.ceil(Math.log10(hi)),
      name: t.pathLoss.distance,
      nameLocation: "middle",
      nameGap: 30,
      ...axisBase(c),
      axisLabel: { ...axisBase(c).axisLabel, formatter: (v: number) => fmtKmLog(v) },
      splitLine: { lineStyle: { color: c.grid, width: 1, type: "solid" } },
    },
    yAxis: {
      type: "value",
      min: Math.floor(Math.min(...ys) / 10) * 10,
      max: Math.ceil(Math.max(...ys) / 10) * 10,
      name: t.pathLoss.axis,
      nameLocation: "end",
      nameGap: 14,
      ...axisBase(c),
      nameTextStyle: { color: c.ink2, fontSize: 12, align: "left" },
      axisLine: { show: false },
    },
    tooltip: {
      ...tooltipBase(c),
      trigger: "item",
      formatter: (p: { seriesName: string; value: number[]; color: string }) => {
        const [d, pl] = p.value;
        const isLost = p.seriesName === t.pathLoss.lost;
        return (
          tipTitle(c, fmtDistance(d ?? 0)) +
          tipRow(c, isLost ? c.lost : c.series[0] ?? c.accent, `${fmtFixed(pl ?? 0, 1)} dB`, isLost ? "> umbral" : t.pathLoss.received)
        );
      },
    },
    series,
  };
}

export function PathLossChart({
  data,
  fit,
  dimmed,
}: {
  data: PathLossResponse;
  fit?: FitOverlay;
  dimmed?: boolean;
}) {
  const colors = useColors();
  const option = useMemo(() => buildOption(data, fit, colors), [data, fit, colors]);
  return <EChart option={option} height={400} dimmed={dimmed} label={t.pathLoss.title} />;
}

export function PathLossLegend({ withFit }: { withFit: boolean }) {
  const dot = (style: React.CSSProperties) => (
    <span className="inline-block h-2.5 w-2.5 rounded-full" style={style} />
  );
  const line = (style: React.CSSProperties) => (
    <span className="inline-block h-0 w-4 border-t-2" style={style} />
  );
  return (
    <ul className="flex flex-wrap items-center gap-x-5 gap-y-1 px-5 pb-1 text-[12.5px] text-ink-2">
      <li className="flex items-center gap-2">
        {dot({ background: "var(--series-1)", opacity: 0.6 })} {t.pathLoss.received}
      </li>
      <li className="flex items-center gap-2">
        {dot({ border: "1.5px solid var(--lost)" })} {t.pathLoss.lost}
      </li>
      {withFit && (
        <>
          <li className="flex items-center gap-2">
            {line({ borderColor: "var(--ink)" })} {t.pathLoss.censoredFit}
          </li>
          <li className="flex items-center gap-2">
            {line({ borderColor: "var(--ink-2)", borderTopStyle: "dashed" })} {t.pathLoss.olsFit}
          </li>
        </>
      )}
    </ul>
  );
}
