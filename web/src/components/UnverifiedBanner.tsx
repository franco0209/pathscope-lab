import { TriangleAlert } from "lucide-react";
import { t } from "@/lib/strings";

export function UnverifiedBanner({ className }: { className?: string }) {
  return (
    <div
      role="note"
      className={
        "flex gap-3 rounded-xl border border-warning/40 bg-warning-wash px-4 py-3 text-[13px] " +
        (className ?? "")
      }
    >
      <TriangleAlert size={18} className="mt-0.5 shrink-0 text-warning-text" />
      <div>
        <div className="font-semibold text-warning-text">{t.sensitivity.unverified}</div>
        <p className="mt-0.5 leading-relaxed text-ink-2">{t.sensitivity.unverifiedBody}</p>
      </div>
    </div>
  );
}
