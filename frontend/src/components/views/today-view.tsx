// Today: where procurement stands and what is waiting for a decision. The
// hero's headline is computed from the data (it says the most urgent true
// thing), the spectrum shows the whole register, and the agent is one
// question away. Below: the headline figures, the top of the register, and
// the rule-derived briefing.
"use client";

import { motion } from "motion/react";
import { KpiPanel } from "@/components/dashboard/kpi-panel";
import { BriefingList, RecommendedActions } from "@/components/dashboard/briefing";
import { DataQualityNotice } from "@/components/dashboard/data-quality-notice";
import { AskBar, DecisionCallout, HowItWorks, TopRisks } from "@/components/dashboard/today-panels";
import { RiskSpectrum } from "@/components/risk/risk-spectrum";
import { Skeleton } from "@/components/ui/kit";
import { useView } from "@/hooks/use-view";
import { useLatestReview, useReviewRunning, useRiskRegister } from "@/hooks/use-risk-review";
import { buildActions, buildInsights } from "@/lib/derive-dashboard-text";
import { DATA_MODE, DATA_MODE_LABEL } from "@/lib/data-mode";
import { formatMoneyCompact, pluralize } from "@/lib/format";
import type { DashboardMetrics } from "@/components/views/types";

export function TodayView({ metrics }: { metrics: DashboardMetrics }) {
  return (
    <>
      <TodayHero metrics={metrics} />
      <HowItWorks
        suppliers={metrics.isLoading ? null : metrics.supplierPerformance.length}
        delayedPos={metrics.isLoading ? null : metrics.delayedPurchaseOrders.length}
      />
      <DecisionCallout />
      <div className="space-y-6">
        <DataQualityNotice issues={metrics.dataQualityIssues} />
        {metrics.isLoading ? <KpiSkeleton /> : <KpiPanel data={metrics} />}
        <div className="grid grid-cols-1 items-start gap-6 @4xl:grid-cols-[minmax(0,1.35fr)_minmax(0,1fr)]">
          <TopRisks count={7} />
          <div className="space-y-6">
            {metrics.isLoading ? (
              <Skeleton className="h-80 rounded-xl" />
            ) : (
              <>
                <BriefingList insights={buildInsights(metrics)} />
                <RecommendedActions groups={buildActions(metrics)} />
              </>
            )}
          </div>
        </div>
      </div>
    </>
  );
}

function useHeadline() {
  const register = useRiskRegister();
  const risks = register.data ?? [];
  const critical = risks.filter((r) => r.severity === "critical");
  const exposure = critical.reduce((sum, r) => sum + r.value_at_risk, 0);

  // The state of the world; what to do about it is the callout's job.
  if (register.isLoading) return null;
  if (critical.length > 0) {
    return {
      lead: pluralize(critical.length, "critical risk"),
      rest: exposure > 0 ? `${critical.length === 1 ? "carries" : "carry"} ${formatMoneyCompact(exposure)} of exposure.` : `${critical.length === 1 ? "needs" : "need"} attention.`,
    };
  }
  if (risks.length > 0) return { lead: pluralize(risks.length, "risk"), rest: "on the register, none critical." };
  if (register.isError) return { lead: "Risk register", rest: "unavailable right now." };
  return { lead: "No procurement risks", rest: "detected right now." };
}

function TodayHero({ metrics }: { metrics: DashboardMetrics }) {
  const { navigate } = useView();
  const register = useRiskRegister();
  const { latest } = useLatestReview();
  const running = useReviewRunning();
  const headline = useHeadline();

  // When the register was read from the server - not "now".
  const updated = register.dataUpdatedAt ? new Date(register.dataUpdatedAt) : null;
  const totalSpend = metrics.spendBySupplier.reduce((s, x) => s + x.total_spend, 0);
  const today = new Date().toLocaleDateString(undefined, { weekday: "long", day: "numeric", month: "long" });

  return (
    <section aria-labelledby="view-title" className="panel relative mb-6 overflow-hidden">
      <div aria-hidden="true" className="grid-lattice pointer-events-none absolute inset-0" />
      <div
        aria-hidden="true"
        className="pointer-events-none absolute -top-40 -right-24 size-[28rem] rounded-full bg-agent/[0.07] blur-3xl dark:bg-agent/[0.1]"
      />
      <div className="relative px-5 pt-5 pb-4 sm:px-7 sm:pt-7">
        <p className="eyebrow flex flex-wrap items-center gap-x-2.5 gap-y-1 text-muted-foreground">
          <span className="flex items-center gap-1.5 text-foreground">
            <span className="relative flex size-1.5">
              <span className="absolute inline-flex size-full animate-ping rounded-full bg-positive opacity-60 motion-reduce:hidden" />
              <span className="relative inline-flex size-1.5 rounded-full bg-positive" />
            </span>
            Live
          </span>
          <span aria-hidden="true" className="max-sm:hidden">/</span>
          <span className="max-sm:hidden">{today}</span>
          {updated && (
            <>
              <span aria-hidden="true">/</span>
              <span>
                Read at {updated.toLocaleTimeString(undefined, { hour: "2-digit", minute: "2-digit" })}
              </span>
            </>
          )}
          <span aria-hidden="true">/</span>
          <span>{DATA_MODE_LABEL[DATA_MODE].short}</span>
        </p>

        <h1
          id="view-title"
          tabIndex={-1}
          className="mt-4 max-w-3xl text-[2rem] leading-[1.08] font-semibold tracking-[-0.035em] text-balance sm:text-[2.625rem]"
        >
          {headline ? (
            <motion.span initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.4, ease: [0.22, 1, 0.36, 1] }}>
              {headline.lead} <span className="text-muted-foreground">{headline.rest}</span>
            </motion.span>
          ) : (
            <>
              <span className="sr-only">Today</span>
              <Skeleton className="h-10 w-3/4 max-w-xl" />
            </>
          )}
        </h1>
        <p className="tabular mt-3 text-sm text-muted-foreground">
          {metrics.isLoading || !register.data ? (
            <Skeleton className="inline-block h-4 w-80 max-w-full align-middle" />
          ) : (
            <>
              {pluralize(register.data.length, "risk")} ranked by rules · {pluralize(metrics.delayedPurchaseOrders.length, "delayed PO")} ·{" "}
              {formatMoneyCompact(totalSpend)} spend across {pluralize(metrics.supplierPerformance.length, "supplier")}
            </>
          )}
        </p>

        <div className="mt-6">
          {register.data && register.data.length > 0 ? (
            <RiskSpectrum
              risks={register.data}
              review={latest.data}
              scanning={running}
              onOpen={(risk) => navigate("risks", { riskTab: "register", riskKey: risk.risk_key })}
            />
          ) : register.isLoading ? (
            <Skeleton className="h-[66px] w-full" />
          ) : null}
        </div>
      </div>
      <div className="relative border-t border-hairline bg-sunken/50 px-5 pt-4 pb-3 backdrop-blur-sm sm:px-7">
        <AskBar />
      </div>
    </section>
  );
}

function KpiSkeleton() {
  return (
    <div className="panel grid grid-cols-2 gap-px overflow-hidden bg-hairline @5xl:grid-cols-5" role="status" aria-label="Loading headline figures">
      {[0, 1, 2, 3, 4].map((i) => (
        <div key={i} className="space-y-3 bg-surface px-5 py-4">
          <Skeleton className="h-3 w-24" />
          <Skeleton className="h-7 w-28" />
          <Skeleton className="h-3 w-20" />
        </div>
      ))}
    </div>
  );
}
