import { useQuery } from "@tanstack/react-query";
import { Card, CardHeader } from "@/components/Card";
import { SensitivityEditor } from "@/components/SensitivityEditor";
import { ErrorState, Loading } from "@/components/states";
import { Select } from "@/components/ui/select";
import { UnverifiedBanner } from "@/components/UnverifiedBanner";
import { PathLossChart, PathLossLegend } from "@/charts/PathLossChart";
import { api } from "@/lib/api";
import { fmtFixed, fmtInt } from "@/lib/format";
import { type Sensitivity, sensKey } from "@/lib/sensitivity";
import { t } from "@/lib/strings";
import type { CampaignSummary, FitParams, RssiMethod } from "@/lib/types";

export function PathLossView({
  campaign,
  sens,
  onSens,
  rssi,
  onRssi,
}: {
  campaign: CampaignSummary;
  sens: Sensitivity;
  onSens: (s: Sensitivity) => void;
  rssi: RssiMethod;
  onRssi: (m: RssiMethod) => void;
}) {
  const key = sensKey(sens);
  const fit = useQuery({
    queryKey: ["fit", campaign.id, rssi, key],
    queryFn: () => api.fit(campaign.id, rssi, sens),
    placeholderData: (prev) => prev,
  });
  const pl = useQuery({
    queryKey: ["pl", campaign.id, rssi, key],
    queryFn: () => api.pathLoss(campaign.id, rssi, sens),
    placeholderData: (prev) => prev,
  });

  const err = fit.error ?? pl.error;
  const busy = fit.isFetching || pl.isFetching;

  return (
    <div className="grid gap-5 xl:grid-cols-[minmax(0,1fr)_340px]">
      <div className="space-y-5">
        {sens === null && <UnverifiedBanner />}
        <Card>
          <CardHeader title={t.pathLoss.title} subtitle={t.pathLoss.subtitle} />
          {err ? (
            <ErrorState error={err} onRetry={() => { fit.refetch(); pl.refetch(); }} />
          ) : !pl.data ? (
            <Loading inline />
          ) : (
            <>
              <PathLossLegend withFit={!!fit.data} />
              <div className="px-3 pb-3">
                <PathLossChart
                  data={pl.data}
                  dimmed={busy}
                  fit={
                    fit.data
                      ? { censored: fit.data.censored, ols: fit.data.ols_received_only, d0: fit.data.d0_m }
                      : undefined
                  }
                />
              </div>
            </>
          )}
        </Card>
      </div>

      <div className="space-y-5">
        <Card>
          <CardHeader title={t.fit.title} subtitle={t.fit.subtitle} />
          <div className="space-y-4 px-5 pb-5">
            {fit.data ? (
              <>
                <FitBlock
                  title={t.fit.censored}
                  hint={t.fit.censoredHint}
                  fit={fit.data.censored}
                  se={fit.data.censored.std_err_n}
                  extra={`${fmtInt(fit.data.censored.n_censored)} de ${fmtInt(fit.data.censored.n_samples)} censurados`}
                  strong
                />
                <FitBlock title={t.fit.ols} hint={t.fit.olsHint} fit={fit.data.ols_received_only} />
              </>
            ) : fit.isPending ? (
              <Loading inline />
            ) : null}
            <div className="flex items-center justify-between gap-3 border-t border-line pt-4 text-[13px] text-ink-2">
              {t.fit.method}
              <Select<RssiMethod>
                label={t.fit.method}
                value={rssi}
                onValueChange={onRssi}
                options={(Object.keys(t.fit.methods) as RssiMethod[]).map((m) => ({
                  value: m,
                  label: t.fit.methods[m],
                }))}
              />
            </div>
          </div>
        </Card>
        <SensitivityEditor sfs={campaign.spreading_factors} value={sens} onApply={onSens} />
      </div>
    </div>
  );
}

function FitBlock({
  title,
  hint,
  fit,
  se,
  extra,
  strong,
}: {
  title: string;
  hint: string;
  fit: FitParams;
  se?: number;
  extra?: string;
  strong?: boolean;
}) {
  return (
    <div>
      <div className="flex items-baseline justify-between">
        <span className="text-[13px] font-semibold">{title}</span>
        {extra && <span className="text-xs text-ink-2">{extra}</span>}
      </div>
      <div className="mt-1 flex items-baseline gap-1.5">
        <span className={"tnum font-semibold tracking-tight " + (strong ? "text-[34px]" : "text-[26px] text-ink-2")}>
          {fmtFixed(fit.n, 2)}
        </span>
        <span className="text-[13px] text-ink-2">
          {t.fit.n}
          {se !== undefined && ` ± ${fmtFixed(se, 2)}`}
        </span>
      </div>
      <dl className="tnum mt-1 flex gap-5 text-[12.5px] text-ink-2">
        <div>
          {t.fit.pl0} <span className="text-ink">{fmtFixed(fit.pl0_db, 1)} dB</span>
        </div>
        <div>
          {t.fit.sigma} <span className="text-ink">{fmtFixed(fit.sigma_db, 1)} dB</span>
        </div>
      </dl>
      <p className="mt-1 text-xs text-ink-3">{hint}</p>
    </div>
  );
}
