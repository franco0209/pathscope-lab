import { useQuery } from "@tanstack/react-query";
import { Download, Table2, TrendingUp } from "lucide-react";
import { useState } from "react";
import { Card, CardHeader } from "@/components/Card";
import { PdrTable, pdrCsv } from "@/components/PdrTable";
import { ErrorState, Loading } from "@/components/states";
import { Button } from "@/components/ui/button";
import { Select } from "@/components/ui/select";
import { PdrChart, PdrLegend } from "@/charts/PdrChart";
import { api } from "@/lib/api";
import { fmtDistance, fmtPct } from "@/lib/format";
import { sfVar } from "@/lib/palette";
import { t } from "@/lib/strings";
import type { CampaignSummary } from "@/lib/types";

export function downloadText(name: string, text: string) {
  const url = URL.createObjectURL(new Blob([text], { type: "text/csv;charset=utf-8" }));
  const a = document.createElement("a");
  a.href = url;
  a.download = name;
  a.click();
  URL.revokeObjectURL(url);
}

export function PdrView({ campaign }: { campaign: CampaignSummary }) {
  const [bin, setBin] = useState("500");
  const [thr, setThr] = useState("0.9");
  const [asTable, setAsTable] = useState(false);
  const q = useQuery({
    queryKey: ["pdr", campaign.id, bin, thr],
    queryFn: () => api.pdr(campaign.id, Number(bin), Number(thr)),
    placeholderData: (prev) => prev,
  });

  if (q.isPending) return <Loading />;
  if (q.isError) return <ErrorState error={q.error} onRetry={() => q.refetch()} />;
  const data = q.data;
  const sfs = campaign.spreading_factors;

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center gap-3">
        <Labelled label={t.pdr.binSize}>
          <Select
            label={t.pdr.binSize}
            value={bin}
            onValueChange={setBin}
            options={["250", "500", "1000", "2000"].map((v) => ({ value: v, label: `${v} m` }))}
          />
        </Labelled>
        <Labelled label={t.pdr.threshold}>
          <Select
            label={t.pdr.threshold}
            value={thr}
            onValueChange={setThr}
            options={["0.5", "0.8", "0.9", "0.95"].map((v) => ({ value: v, label: fmtPct(Number(v)) }))}
          />
        </Labelled>
      </div>

      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        {sfs.map((sf) => {
          const r = data.range_m[String(sf)];
          return (
            <Card key={sf} className="px-5 py-4">
              <div className="flex items-center gap-2 text-[12.5px] text-ink-2">
                <span className="inline-block h-0 w-4 border-t-2" style={{ borderColor: sfVar(sf) }} />
                SF{sf} · {t.pdr.rangeAt(data.threshold)}
              </div>
              <div className="mt-1 text-[26px] leading-none font-semibold tracking-tight">
                {r == null ? t.pdr.notObserved : fmtDistance(r)}
              </div>
              {r == null && <div className="mt-2 text-xs text-ink-2">{t.pdr.notObservedHint}</div>}
            </Card>
          );
        })}
      </div>

      <Card>
        <CardHeader
          title={t.pdr.title}
          subtitle={t.pdr.subtitle}
          actions={
            <Button variant="secondary" size="sm" onClick={() => setAsTable((v) => !v)}>
              {asTable ? <TrendingUp size={15} /> : <Table2 size={15} />}
              {asTable ? t.chartView : t.tableView}
            </Button>
          }
        />
        {asTable ? (
          <PdrTable bins={data.bins} />
        ) : (
          <>
            <PdrLegend sfs={sfs} />
            <div className="px-3 pb-3">
              <PdrChart data={data} dimmed={q.isFetching} />
            </div>
          </>
        )}
        <div className="flex justify-end border-t border-line px-4 py-2.5">
          <Button variant="ghost" size="sm" onClick={() => downloadText(`pdr-${campaign.name}.csv`, pdrCsv(data.bins))}>
            <Download size={15} /> CSV
          </Button>
        </div>
      </Card>
    </div>
  );
}

function Labelled({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="flex items-center gap-2 text-[12.5px] text-ink-2">
      {label}
      {children}
    </div>
  );
}
