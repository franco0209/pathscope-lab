import { useQuery, useQueryClient } from "@tanstack/react-query";
import { MapPinned } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { EmptyState, ErrorState, Loading } from "@/components/states";
import { Sidebar } from "@/components/Sidebar";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { TooltipProvider } from "@/components/ui/tooltip";
import { useTheme } from "@/hooks/useTheme";
import { api } from "@/lib/api";
import { fmtInt } from "@/lib/format";
import type { Sensitivity } from "@/lib/sensitivity";
import { t } from "@/lib/strings";
import type { CampaignSummary, RssiMethod } from "@/lib/types";
import { DataView } from "@/views/DataView";
import { Overview } from "@/views/Overview";
import { PathLossView } from "@/views/PathLossView";
import { NewCampaign } from "@/views/NewCampaign";
import { PdrView } from "@/views/PdrView";

const NEW = "\u0000new"; // not a valid file path, so it cannot clash with a campaign
const fromHash = () => {
  const h = decodeURIComponent(location.hash.replace(/^#\/?/, ""));
  return h === "new" ? NEW : h || null;
};

export default function App() {
  const { pref, cycle } = useTheme();
  const qc = useQueryClient();
  const [selected, setSelected] = useState<string | null>(fromHash);
  const [tab, setTab] = useState("overview");
  const [sens, setSens] = useState<Sensitivity>(null);
  const [rssi, setRssi] = useState<RssiMethod>("power_subtraction");

  useEffect(() => {
    const on = () => setSelected(fromHash());
    window.addEventListener("hashchange", on);
    return () => window.removeEventListener("hashchange", on);
  }, []);

  const select = useCallback((p: string) => {
    location.hash = `/${encodeURIComponent(p)}`;
    setSens(null); // sensitivities belong to the receiver of one campaign
    setTab("overview");
  }, []);

  const creating = selected === NEW;
  const startNew = useCallback(() => {
    location.hash = "/new";
  }, []);

  const files = useQuery({ queryKey: ["files"], queryFn: api.files });
  const campaign = useQuery({
    queryKey: ["campaign", selected],
    queryFn: () => api.open(selected as string),
    enabled: selected !== null && !creating,
    staleTime: Infinity,
    retry: false,
  });

  return (
    <TooltipProvider>
      <div className="flex h-full">
        <Sidebar
          files={files.data?.campaigns}
          selected={creating ? null : selected}
          onSelect={select}
          onNew={startNew}
          creating={creating}
          themePref={pref}
          onCycleTheme={cycle}
        />
        <main className="min-w-0 flex-1 overflow-auto">
          <div className="mx-auto max-w-[1240px] px-8 py-7">
            {creating ? (
              <NewCampaign onCreated={select} />
            ) : files.isError ? (
              <ErrorState error={files.error} onRetry={() => files.refetch()} />
            ) : selected === null ? (
              files.data && files.data.campaigns.length === 0 ? (
                <EmptyState title={t.noCampaigns} body={t.noCampaignsHint} />
              ) : (
                <EmptyState icon={<MapPinned size={22} />} title={t.chooseCampaign} body={t.chooseCampaignHint} />
              )
            ) : campaign.isPending ? (
              <Loading />
            ) : campaign.isError ? (
              <ErrorState
                error={campaign.error}
                onRetry={() => qc.invalidateQueries({ queryKey: ["campaign", selected] })}
              />
            ) : (
              <CampaignPage
                campaign={campaign.data}
                tab={tab}
                onTab={setTab}
                sens={sens}
                onSens={setSens}
                rssi={rssi}
                onRssi={setRssi}
              />
            )}
          </div>
        </main>
      </div>
    </TooltipProvider>
  );
}

function CampaignPage({
  campaign,
  tab,
  onTab,
  sens,
  onSens,
  rssi,
  onRssi,
}: {
  campaign: CampaignSummary;
  tab: string;
  onTab: (t: string) => void;
  sens: Sensitivity;
  onSens: (s: Sensitivity) => void;
  rssi: RssiMethod;
  onRssi: (m: RssiMethod) => void;
}) {
  return (
    <Tabs value={tab} onValueChange={onTab}>
      <header className="mb-1 flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">{campaign.name}</h1>
          <p className="tnum mt-1 text-[13px] text-ink-2">
            {campaign.frequency_mhz} MHz · {fmtInt(campaign.packets_sent)} paquetes · SF{" "}
            {campaign.spreading_factors.join(", ")} · antena TX {campaign.transmitter.antenna_height_m} m
          </p>
        </div>
        <TabsList>
          <TabsTrigger value="overview">{t.tabs.overview}</TabsTrigger>
          <TabsTrigger value="pdr">{t.tabs.pdr}</TabsTrigger>
          <TabsTrigger value="pathloss">{t.tabs.pathLoss}</TabsTrigger>
          <TabsTrigger value="data">{t.tabs.data}</TabsTrigger>
        </TabsList>
      </header>
      <TabsContent value="overview">
        <Overview campaign={campaign} />
      </TabsContent>
      <TabsContent value="pdr">
        <PdrView campaign={campaign} />
      </TabsContent>
      <TabsContent value="pathloss">
        <PathLossView campaign={campaign} sens={sens} onSens={onSens} rssi={rssi} onRssi={onRssi} />
      </TabsContent>
      <TabsContent value="data">
        <DataView campaign={campaign} />
      </TabsContent>
    </Tabs>
  );
}
