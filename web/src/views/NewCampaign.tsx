import { useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, FileText, Upload, X } from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";
import { Card, CardHeader } from "@/components/Card";
import { Button } from "@/components/ui/button";
import { api, ApiError, type NewCampaignResult } from "@/lib/api";
import { detectSlot, SLOTS, type Slot } from "@/lib/csvSlots";
import { t } from "@/lib/strings";
import { cn } from "@/lib/utils";

const N = t.newCampaign;

interface Station {
  lat?: string;
  lon?: string;
  height: string;
  gain: string;
  cable: string;
}

/** Number fields stay text while typing; null means "not a number yet". */
const num = (s: string): number | null => {
  const v = s.trim().replace(",", ".");
  return v !== "" && Number.isFinite(Number(v)) ? Number(v) : null;
};

export function NewCampaign({ onCreated }: { onCreated: (campaignYaml: string) => void }) {
  const qc = useQueryClient();
  const [name, setName] = useState("");
  const [freq, setFreq] = useState("915");
  const [tx, setTx] = useState<Station>({ lat: "", lon: "", height: "", gain: "0", cable: "0" });
  const [rx, setRx] = useState<Station>({ height: "1.5", gain: "0", cable: "0" });
  const [files, setFiles] = useState<Partial<Record<Slot, File>>>({});
  const [rejected, setRejected] = useState<string[]>([]);
  const [result, setResult] = useState<NewCampaignResult | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  const [busy, setBusy] = useState<"check" | "create" | null>(null);
  const [touched, setTouched] = useState(false);

  const settings = useMemo(() => {
    const f = num(freq);
    const parts = {
      lat: num(tx.lat ?? ""),
      lon: num(tx.lon ?? ""),
      txH: num(tx.height),
      txG: num(tx.gain),
      txC: num(tx.cable),
      rxH: num(rx.height),
      rxG: num(rx.gain),
      rxC: num(rx.cable),
    };
    const complete = name.trim() !== "" && f !== null && Object.values(parts).every((v) => v !== null);
    if (!complete) return null;
    return {
      name: name.trim(),
      frequency_mhz: f,
      transmitter: {
        lat: parts.lat,
        lon: parts.lon,
        antenna_height_m: parts.txH,
        antenna_gain_dbi: parts.txG,
        cable_loss_db: parts.txC,
      },
      receiver: {
        antenna_height_m: parts.rxH,
        antenna_gain_dbi: parts.rxG,
        cable_loss_db: parts.rxC,
      },
    };
  }, [name, freq, tx, rx]);

  const allFiles = SLOTS.every((s) => files[s]);
  const ready = settings !== null && allFiles;
  // Any edit makes an earlier check obsolete.
  useEffect(() => {
    setResult(null);
    setError(null);
  }, [settings, files]);

  async function addFiles(list: FileList | File[]) {
    const next = { ...files };
    const bad: string[] = [];
    for (const file of Array.from(list)) {
      const slot = await detectSlot(file);
      if (slot) next[slot] = file;
      else bad.push(file.name);
    }
    setFiles(next);
    setRejected(bad);
  }

  async function run(dry: boolean) {
    setTouched(true);
    if (!ready) return;
    setBusy(dry ? "check" : "create");
    setError(null);
    try {
      const r = await api.newCampaign(settings, files as Record<string, File>, dry);
      if (dry) setResult(r);
      else {
        await qc.invalidateQueries({ queryKey: ["files"] });
        onCreated(r.campaign_yaml);
      }
    } catch (e) {
      setError(e instanceof ApiError ? e : new ApiError(String(e), 0));
    } finally {
      setBusy(null);
    }
  }

  return (
    <div className="max-w-3xl">
      <h1 className="text-2xl font-semibold tracking-tight">{N.title}</h1>
      <p className="mt-1 mb-5 text-[13px] text-ink-2">{N.subtitle}</p>

      <Card className="mb-5">
        <CardHeader title={N.settings} />
        <div className="grid gap-4 px-5 pb-5 sm:grid-cols-3">
          <Field wide label={N.name} hint={N.nameHint} value={name} onChange={setName} text invalid={touched && !name.trim()} />
          <Field label={N.frequency} value={freq} onChange={setFreq} invalid={touched && num(freq) === null} />
          <fieldset className="contents">
            <legend className="sr-only">{N.tx}</legend>
            <h3 className="col-span-full mt-1 text-[13px] font-semibold">{N.tx}</h3>
            <Field label={N.lat} value={tx.lat ?? ""} onChange={(v) => setTx({ ...tx, lat: v })} invalid={touched && num(tx.lat ?? "") === null} />
            <Field label={N.lon} value={tx.lon ?? ""} onChange={(v) => setTx({ ...tx, lon: v })} invalid={touched && num(tx.lon ?? "") === null} />
            <Field label={N.height} value={tx.height} onChange={(v) => setTx({ ...tx, height: v })} invalid={touched && num(tx.height) === null} />
            <Field label={N.gain} value={tx.gain} onChange={(v) => setTx({ ...tx, gain: v })} invalid={touched && num(tx.gain) === null} />
            <Field label={N.cable} value={tx.cable} onChange={(v) => setTx({ ...tx, cable: v })} invalid={touched && num(tx.cable) === null} />
          </fieldset>
          <fieldset className="contents">
            <legend className="sr-only">{N.rx}</legend>
            <h3 className="col-span-full mt-1 text-[13px] font-semibold">{N.rx}</h3>
            <Field label={N.height} value={rx.height} onChange={(v) => setRx({ ...rx, height: v })} invalid={touched && num(rx.height) === null} />
            <Field label={N.gain} value={rx.gain} onChange={(v) => setRx({ ...rx, gain: v })} invalid={touched && num(rx.gain) === null} />
            <Field label={N.cable} value={rx.cable} onChange={(v) => setRx({ ...rx, cable: v })} invalid={touched && num(rx.cable) === null} />
          </fieldset>
        </div>
      </Card>

      <Card className="mb-5">
        <CardHeader title={N.files} subtitle={N.filesHint} />
        <div className="px-5 pb-5">
          <DropZone onFiles={addFiles} />
          {rejected.length > 0 && (
            <p role="alert" className="mt-2 text-[12.5px] text-critical">
              {N.unrecognized} {rejected.join(", ")}
            </p>
          )}
          <ul className="mt-4 space-y-2">
            {SLOTS.map((slot) => {
              const f = files[slot];
              return (
                <li key={slot} className="flex items-center gap-3 rounded-lg border border-line px-3 py-2.5">
                  <FileText size={16} className={f ? "text-accent-text" : "text-ink-3"} />
                  <div className="min-w-0 flex-1">
                    <div className="text-[13px] font-medium">{N.slots[slot]}</div>
                    <div className="truncate text-xs text-ink-2">
                      {f ? f.name : <span className="font-mono">{N.slotCols[slot]}</span>}
                    </div>
                  </div>
                  {f ? (
                    <Button
                      variant="ghost"
                      size="sm"
                      aria-label={`${N.remove} ${N.slots[slot]}`}
                      onClick={() => setFiles(({ [slot]: _, ...rest }) => rest)}
                    >
                      <X size={15} />
                    </Button>
                  ) : (
                    <span className="text-xs text-ink-3">{N.missing}</span>
                  )}
                </li>
              );
            })}
          </ul>
        </div>
      </Card>

      {error && (
        <div role="alert" className="mb-5 rounded-card border border-critical bg-critical-wash p-4">
          <div className="text-[13px] font-semibold text-critical">
            {error.status === 409 ? N.exists : error.issues.length ? N.problems : error.message}
          </div>
          {error.issues.length > 0 && (
            <ul className="mt-2 max-h-56 overflow-auto font-mono text-xs leading-relaxed text-ink">
              {error.issues.map((m, i) => (
                <li key={i}>{m}</li>
              ))}
            </ul>
          )}
        </div>
      )}
      {result && (
        <div role="status" className="mb-5 flex gap-3 rounded-card border border-line bg-surface p-4">
          <CheckCircle2 size={18} className="mt-0.5 shrink-0 text-good" />
          <div className="text-[13px]">
            <div className="font-semibold">{N.ok}</div>
            <div className="mt-0.5 text-ink-2">
              {N.summary(result.packets_sent, result.packets_received, result.packets_without_position)}
            </div>
            {result.exists && <div className="mt-1 text-critical">{N.exists}</div>}
          </div>
        </div>
      )}

      <div className="flex items-center gap-3">
        <Button variant="secondary" disabled={busy !== null} onClick={() => run(true)}>
          {busy === "check" ? N.checking : N.check}
        </Button>
        <Button disabled={busy !== null || !!result?.exists} onClick={() => run(false)}>
          {busy === "create" ? N.creating : N.create}
        </Button>
        {touched && !allFiles && <span className="text-xs text-critical">{N.needFiles}</span>}
      </div>
    </div>
  );
}

function Field({
  label,
  hint,
  value,
  onChange,
  text,
  invalid,
  wide,
}: {
  wide?: boolean;
  label: string;
  hint?: string;
  value: string;
  onChange: (v: string) => void;
  text?: boolean;
  invalid?: boolean;
}) {
  return (
    <label className={cn("block", wide && "sm:col-span-2")}>
      <span className="mb-1 block text-xs font-medium text-ink-2">{label}</span>
      <input
        value={value}
        onChange={(e) => onChange(e.target.value)}
        inputMode={text ? "text" : "decimal"}
        aria-invalid={invalid || undefined}
        className={cn(
          "h-9 w-full rounded-lg border bg-surface px-3 text-[13px] outline-none focus:border-accent focus:ring-2 focus:ring-accent-wash",
          invalid ? "border-critical" : "border-line",
        )}
      />
      {invalid && !text && <span className="mt-1 block text-xs text-critical">{N.badNumber}</span>}
      {hint && !invalid && <span className="mt-1 block text-xs text-ink-3">{hint}</span>}
    </label>
  );
}

function DropZone({ onFiles }: { onFiles: (f: FileList | File[]) => void }) {
  const input = useRef<HTMLInputElement>(null);
  const [over, setOver] = useState(false);
  return (
    <div
      role="button"
      tabIndex={0}
      onClick={() => input.current?.click()}
      onKeyDown={(e) => (e.key === "Enter" || e.key === " ") && input.current?.click()}
      onDragOver={(e) => {
        e.preventDefault();
        setOver(true);
      }}
      onDragLeave={() => setOver(false)}
      onDrop={(e) => {
        e.preventDefault();
        setOver(false);
        onFiles(e.dataTransfer.files);
      }}
      className={cn(
        "flex cursor-pointer flex-col items-center gap-2 rounded-xl border border-dashed px-4 py-8 text-center text-[13px] text-ink-2 transition-colors",
        over ? "border-accent bg-accent-wash" : "border-axis hover:bg-surface-2",
      )}
    >
      <Upload size={20} />
      {N.drop}
      <input
        ref={input}
        type="file"
        accept=".csv,text/csv"
        multiple
        hidden
        onChange={(e) => {
          if (e.target.files) onFiles(e.target.files);
          e.target.value = "";
        }}
      />
    </div>
  );
}
