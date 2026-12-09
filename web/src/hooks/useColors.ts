import { useEffect, useState } from "react";
import { cssColor } from "@/lib/palette";

export interface Colors {
  surface: string;
  ink: string;
  ink2: string;
  grid: string;
  axis: string;
  accent: string;
  lost: string;
  series: string[]; // slots 1-6
}

function read(): Colors {
  return {
    surface: cssColor("--surface"),
    ink: cssColor("--ink"),
    ink2: cssColor("--ink-2"),
    grid: cssColor("--grid"),
    axis: cssColor("--axis"),
    accent: cssColor("--accent"),
    lost: cssColor("--lost"),
    series: [1, 2, 3, 4, 5, 6].map((i) => cssColor(`--series-${i}`)),
  };
}

/** Concrete colors for canvas libraries; re-read whenever the theme attribute changes. */
export function useColors(): Colors {
  const [colors, setColors] = useState<Colors>(read);
  useEffect(() => {
    const obs = new MutationObserver(() => setColors(read()));
    obs.observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme"] });
    return () => obs.disconnect();
  }, []);
  return colors;
}
