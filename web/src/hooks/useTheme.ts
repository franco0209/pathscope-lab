import { useCallback, useEffect, useState } from "react";

/** "system" follows the OS setting live (Apple HIG, dark-mode.md: avoid an app-specific
 *  appearance setting). Light/dark are an explicit override, e.g. to export figures. */
export type ThemePref = "system" | "light" | "dark";
export type Theme = "light" | "dark";
const KEY = "pathscope-theme";
const ORDER: ThemePref[] = ["system", "light", "dark"];

const systemTheme = (): Theme =>
  matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";

function initial(): ThemePref {
  const saved = localStorage.getItem(KEY);
  return saved === "light" || saved === "dark" ? saved : "system";
}

export function useTheme() {
  const [pref, setPref] = useState<ThemePref>(initial);
  const [system, setSystem] = useState<Theme>(systemTheme);

  useEffect(() => {
    const mq = matchMedia("(prefers-color-scheme: dark)");
    const on = () => setSystem(mq.matches ? "dark" : "light");
    mq.addEventListener("change", on);
    return () => mq.removeEventListener("change", on);
  }, []);

  const theme: Theme = pref === "system" ? system : pref;
  useEffect(() => {
    document.documentElement.dataset.theme = theme;
  }, [theme]);

  const cycle = useCallback(() => {
    setPref((cur) => {
      const next = ORDER[(ORDER.indexOf(cur) + 1) % ORDER.length] ?? "system";
      if (next === "system") localStorage.removeItem(KEY);
      else localStorage.setItem(KEY, next);
      return next;
    });
  }, []);

  return { theme, pref, cycle };
}
