import { fmtInt, fmtPct } from "@/lib/format";
import { sfVar } from "@/lib/palette";
import { t } from "@/lib/strings";
import type { PdrBin } from "@/lib/types";

export function PdrTable({ bins, tall = false }: { bins: PdrBin[]; tall?: boolean }) {
  return (
    <div className={(tall ? "max-h-[calc(100vh-240px)]" : "max-h-[420px]") + " overflow-auto"}>
      <table className="tnum w-full text-[13px]">
        <thead className="sticky top-0 bg-surface text-left text-xs text-ink-2">
          <tr className="border-b border-line">
            {[t.data.sf, t.data.from, t.data.to, t.pdr.sent, t.pdr.received, t.data.pdr, t.data.low, t.data.high].map(
              (h, i) => (
                <th key={h} className={"px-4 py-2.5 font-medium " + (i ? "text-right" : "")}>
                  {h}
                </th>
              ),
            )}
          </tr>
        </thead>
        <tbody>
          {bins.map((b) => (
            <tr key={`${b.sf}-${b.bin_start_m}`} className="border-b border-line/60 last:border-0 hover:bg-surface-2">
              <td className="px-4 py-2">
                <span className="inline-flex items-center gap-2">
                  <span className="inline-block h-0 w-3 border-t-2" style={{ borderColor: sfVar(b.sf ?? 7) }} />
                  {b.sf ? `SF${b.sf}` : "Todos"}
                </span>
              </td>
              <td className="px-4 py-2 text-right">{fmtInt(b.bin_start_m)}</td>
              <td className="px-4 py-2 text-right">{fmtInt(b.bin_end_m)}</td>
              <td className="px-4 py-2 text-right">{fmtInt(b.n_sent)}</td>
              <td className="px-4 py-2 text-right">{fmtInt(b.n_received)}</td>
              <td className="px-4 py-2 text-right font-medium text-ink">{fmtPct(b.pdr, 1)}</td>
              <td className="px-4 py-2 text-right text-ink-2">{fmtPct(b.pdr_low, 1)}</td>
              <td className="px-4 py-2 text-right text-ink-2">{fmtPct(b.pdr_high, 1)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function pdrCsv(bins: PdrBin[]): string {
  const head = "sf,bin_start_m,bin_end_m,n_sent,n_received,pdr,pdr_low,pdr_high";
  const rows = bins.map((b) =>
    [b.sf ?? "", b.bin_start_m, b.bin_end_m, b.n_sent, b.n_received, b.pdr, b.pdr_low, b.pdr_high].join(","),
  );
  return [head, ...rows].join("\n") + "\n";
}
