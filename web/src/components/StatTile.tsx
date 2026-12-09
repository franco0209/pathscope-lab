import type { ReactNode } from "react";
import { Card } from "./Card";

export function StatTile({
  label,
  value,
  hint,
  tone = "default",
}: {
  label: string;
  value: ReactNode;
  hint?: ReactNode;
  tone?: "default" | "good" | "warn";
}) {
  return (
    <Card className="px-5 py-4">
      <div className="text-[12.5px] text-ink-2">{label}</div>
      <div
        className={
          "mt-1 text-[28px] leading-none font-semibold tracking-tight " +
          (tone === "warn" ? "text-warning-text" : "text-ink")
        }
      >
        {value}
      </div>
      {hint && <div className="mt-2 text-xs text-ink-2">{hint}</div>}
    </Card>
  );
}
