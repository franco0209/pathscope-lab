import { useQuery } from "@tanstack/react-query";
import { Download } from "lucide-react";
import { Card, CardHeader } from "@/components/Card";
import { PdrTable, pdrCsv } from "@/components/PdrTable";
import { ErrorState, Loading } from "@/components/states";
import { Button } from "@/components/ui/button";
import { api } from "@/lib/api";
import { t } from "@/lib/strings";
import type { CampaignSummary } from "@/lib/types";
import { downloadText } from "./PdrView";

export function DataView({ campaign }: { campaign: CampaignSummary }) {
  const q = useQuery({
    queryKey: ["pdr", campaign.id, "500", "0.9"],
    queryFn: () => api.pdr(campaign.id, 500, 0.9),
  });
  if (q.isPending) return <Loading />;
  if (q.isError) return <ErrorState error={q.error} onRetry={() => q.refetch()} />;
  return (
    <Card>
      <CardHeader
        title={t.data.pdrTable}
        subtitle={t.pdr.subtitle}
        actions={
          <Button variant="secondary" size="sm" onClick={() => downloadText(`pdr-${campaign.name}.csv`, pdrCsv(q.data.bins))}>
            <Download size={15} /> CSV
          </Button>
        }
      />
      <PdrTable bins={q.data.bins} tall />
    </Card>
  );
}
