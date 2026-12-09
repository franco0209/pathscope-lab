import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Card, CardHeader } from "@/components/Card";
import { ErrorState, Loading } from "@/components/states";
import { StatTile } from "@/components/StatTile";
import { Switch } from "@/components/ui/switch";
import { fmtDistance, fmtInt, fmtPct } from "@/lib/format";
import { api } from "@/lib/api";
import { t } from "@/lib/strings";
import type { CampaignSummary } from "@/lib/types";
import { RouteMap } from "@/map/RouteMap";

export function Overview({ campaign }: { campaign: CampaignSummary }) {
  const [basemap, setBasemap] = useState(false);
  const [ringStep, setRingStep] = useState<number | null>(null);
  const packets = useQuery({
    queryKey: ["packets", campaign.id],
    queryFn: () => api.packets(campaign.id, 3000),
  });
  const lost = campaign.packets_sent - campaign.packets_received;

  return (
    <div className="space-y-5">
      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        <StatTile
          label={t.stats.pdr}
          value={fmtPct(campaign.packets_received / Math.max(campaign.packets_sent, 1), 1)}
          hint={`${fmtInt(campaign.packets_received)} de ${fmtInt(campaign.packets_sent)}`}
        />
        <StatTile label={t.stats.lost} value={fmtInt(lost)} hint={`${t.stats.sent}: ${fmtInt(campaign.packets_sent)}`} />
        <StatTile
          label={t.stats.maxDistance}
          value={campaign.max_distance_m ? fmtDistance(campaign.max_distance_m) : "—"}
          hint={`SF ${campaign.spreading_factors.join(", ")}`}
        />
        <StatTile
          label={t.stats.noPosition}
          value={fmtInt(campaign.packets_without_position)}
          tone={campaign.packets_without_position > 0 ? "warn" : "default"}
          hint={campaign.packets_without_position > 0 ? "Excluidos del análisis por distancia" : "Toda la ruta tiene GPS"}
        />
      </div>

      <Card className="overflow-hidden">
        <CardHeader
          title={t.map.title}
          subtitle={packets.data?.thinned ? t.map.thinned(packets.data.features.length, packets.data.total) : undefined}
          actions={
            <label className="flex cursor-pointer items-center gap-2 text-[12.5px] text-ink-2" title={t.map.basemapHint}>
              <Switch checked={basemap} onCheckedChange={setBasemap} label={t.map.basemap} />
              {t.map.basemap}
            </label>
          }
        />
        <div className="relative h-[520px] border-t border-line">
          {packets.isPending ? (
            <Loading inline />
          ) : packets.isError ? (
            <ErrorState error={packets.error} onRetry={() => packets.refetch()} />
          ) : (
            <RouteMap campaign={campaign} packets={packets.data} basemap={basemap} onRingStep={setRingStep} />
          )}
          <ul className="pointer-events-none absolute bottom-9 left-3 flex flex-col gap-1.5 rounded-xl border border-line bg-surface/90 px-3 py-2.5 text-xs text-ink-2 backdrop-blur">
            <li className="flex items-center gap-2">
              <span className="inline-block h-2.5 w-2.5 rounded-full" style={{ background: "var(--series-1)" }} />
              {t.map.received}
            </li>
            <li className="flex items-center gap-2">
              <span className="inline-block h-2.5 w-2.5 rounded-full border-[1.75px]" style={{ borderColor: "var(--lost)" }} />
              {t.map.lost}
            </li>
            <li className="flex items-center gap-2">
              <span className="inline-block h-2.5 w-2.5 rounded-full border-2 border-surface bg-ink" style={{ boxShadow: "0 0 0 1px var(--ink)" }} />
              {t.map.transmitter}
            </li>
            {ringStep && <li className="text-ink-3">Anillos cada {fmtDistance(ringStep)}</li>}
          </ul>
        </div>
      </Card>
    </div>
  );
}
