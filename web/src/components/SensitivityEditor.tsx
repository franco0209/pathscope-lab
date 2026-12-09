import { useEffect, useState } from "react";
import { Card, CardHeader } from "@/components/Card";
import { Button } from "@/components/ui/button";
import { type Sensitivity, TYPICAL_SENSITIVITY_125KHZ, validSensitivity } from "@/lib/sensitivity";
import { t } from "@/lib/strings";

export function SensitivityEditor({
  sfs,
  value,
  onApply,
}: {
  sfs: number[];
  value: Sensitivity;
  onApply: (s: Sensitivity) => void;
}) {
  const initial = () =>
    Object.fromEntries(
      sfs.map((sf) => [sf, String(value?.[sf] ?? TYPICAL_SENSITIVITY_125KHZ[sf] ?? -130)]),
    ) as Record<number, string>;
  const [draft, setDraft] = useState<Record<number, string>>(initial);
  useEffect(() => setDraft(initial()), [value, sfs.join(",")]); // eslint-disable-line react-hooks/exhaustive-deps

  const parsed = validSensitivity(draft, sfs);
  const invalid = parsed === "invalid";

  return (
    <Card>
      <CardHeader title={t.sensitivity.title} subtitle={t.sensitivity.hint} />
      <div className="space-y-2 px-5 pb-4">
        {sfs.map((sf) => (
          <label key={sf} className="flex items-center justify-between gap-3 text-[13px]">
            <span className="text-ink-2">SF{sf}</span>
            <span className="flex items-center gap-2">
              <input
                inputMode="decimal"
                aria-label={`Sensibilidad SF${sf}`}
                value={draft[sf] ?? ""}
                onChange={(e) => setDraft((d) => ({ ...d, [sf]: e.target.value }))}
                className="tnum h-9 w-24 rounded-lg border border-line bg-surface px-2.5 text-right text-ink"
              />
              <span className="w-8 text-xs text-ink-2">{t.sensitivity.dbm}</span>
            </span>
          </label>
        ))}
        <div className="flex gap-2 pt-2">
          <Button
            variant="primary"
            size="sm"
            disabled={invalid}
            onClick={() => !invalid && onApply(parsed)}
          >
            {t.sensitivity.apply}
          </Button>
          <Button variant="ghost" size="sm" disabled={value === null} onClick={() => onApply(null)}>
            {t.sensitivity.reset}
          </Button>
        </div>
        {invalid && (
          <p role="alert" className="text-xs text-critical">
            Introduce valores entre −170 y 0 dBm.
          </p>
        )}
      </div>
    </Card>
  );
}
