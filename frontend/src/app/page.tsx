// The single dashboard page. The agent leads; the sections below give the
// numbers it answers from. Metrics are fetched once here and passed down,
// and every derived figure is computed from them on the client.
"use client";

import { useEffect } from "react";
import { RefreshCw } from "lucide-react";
import { Button } from "@/components/ui/button";
import { useDashboardMetrics } from "@/hooks/use-metrics";
import { buildInsights, buildActions } from "@/lib/derive-dashboard-text";
import { AuthGate } from "@/components/auth/auth-gate";
import { AgentProvider } from "@/components/agent/agent-context";
import { Hero } from "@/components/agent/hero";
import { TopBar } from "@/components/shell/top-bar";
import { SectionShell } from "@/components/shell/section-shell";
import { KpiPanel } from "@/components/dashboard/kpi-panel";
import { Briefing } from "@/components/dashboard/briefing";
import { ProcurementAnalytics } from "@/components/dashboard/procurement-analytics";
import { DetailedDataTabs } from "@/components/dashboard/detailed-data-tabs";
import { GenerateReportButton } from "@/components/dashboard/generate-report-button";
import { DataQualityNotice } from "@/components/dashboard/data-quality-notice";
import { RiskReviewSection } from "@/components/risk/risk-review-section";
import { DATA_MODE, DATA_MODE_LABEL } from "@/lib/data-mode";
import {
  KpiSkeletons,
  BriefingSkeletons,
  ChartSkeletons,
  TableSkeleton,
} from "@/components/dashboard/skeletons";

// The dashboard only renders for an authenticated session; AuthGate shows
// the login screen otherwise. The server enforces this independently - the
// gate just avoids rendering a page whose every request would 401.
export default function DashboardPage() {
  return (
    <AuthGate>
      <AgentProvider>
        <Dashboard />
      </AgentProvider>
    </AuthGate>
  );
}

function Dashboard() {
  const metrics = useDashboardMetrics();

  // A link like /#analytics arrives before the sections exist (they render
  // after the session check), so the browser's own jump finds nothing.
  // Once the data has laid the page out, go to the requested section.
  const ready = !metrics.isLoading;

  // Arriving from the sign-in screen keeps its scroll position (on a phone
  // the button sits below the fold); start the dashboard at the top.
  useEffect(() => {
    if (!window.location.hash) window.scrollTo(0, 0);
  }, []);

  useEffect(() => {
    if (!ready || !window.location.hash) return;
    document.getElementById(window.location.hash.slice(1))?.scrollIntoView({ block: "start" });
  }, [ready]);

  return (
    <>
      <a
        href="#overview"
        className="sr-only focus:not-sr-only focus:fixed focus:top-3 focus:left-3 focus:z-50 focus:rounded-md focus:bg-foreground focus:px-3 focus:py-2 focus:text-sm focus:text-background"
      >
        Skip to the overview
      </a>
      <TopBar />

      <main className="mx-auto w-full max-w-[1320px] flex-1 px-4 sm:px-6">
        <Hero
          supplierPerformance={metrics.supplierPerformance}
          delayedPurchaseOrders={metrics.delayedPurchaseOrders}
          metricsLoading={metrics.isLoading}
        />

        {metrics.isError && (
          <div
            role="alert"
            className="my-6 flex flex-wrap items-center gap-3 rounded-xl border border-destructive/30 bg-destructive/8 px-4 py-3 text-sm"
          >
            <span className="min-w-0 flex-1 text-destructive">
              Could not load data from the API. Confirm the backend is running and reachable.
            </span>
            <Button variant="outline" size="sm" onClick={metrics.retryFailed}>
              <RefreshCw /> Retry
            </Button>
          </div>
        )}

        <SectionShell
          id="overview"
          index="01"
          eyebrow="Executive overview"
          title="Where procurement stands right now"
          description="Headline figures, a rule-derived briefing, and the actions it recommends. Hand any line to the agent to dig in."
        >
          <div className="space-y-6">
            <DataQualityNotice issues={metrics.dataQualityIssues} />
            {metrics.isLoading ? <KpiSkeletons /> : <KpiPanel data={metrics} />}
            {metrics.isLoading ? (
              <BriefingSkeletons />
            ) : (
              <Briefing insights={buildInsights(metrics)} actions={buildActions(metrics)} />
            )}
          </div>
        </SectionShell>

        <SectionShell
          id="risk"
          index="02"
          eyebrow="AI Risk Review"
          title="Detect, investigate, approve"
          description="Rules find and rank the risks. The AI investigates the top ones and proposes actions. A person decides, and every step is audited."
        >
          <RiskReviewSection />
        </SectionShell>

        <SectionShell
          id="analytics"
          index="03"
          eyebrow="Procurement analytics"
          title="Spend, reliability and delay"
          description="Which suppliers carry the most money, which deliver on time, and where the two collide."
        >
          {metrics.isLoading ? (
            <ChartSkeletons />
          ) : (
            <ProcurementAnalytics
              spendBySupplier={metrics.spendBySupplier}
              supplierPerformance={metrics.supplierPerformance}
              reorderRecommendations={metrics.reorderRecommendations}
              topDelayedSuppliers={metrics.topDelayedSuppliers}
            />
          )}
        </SectionShell>

        <SectionShell
          id="data"
          index="04"
          eyebrow="Detailed Procurement Data"
          title="The rows behind every number"
          description="Search, sort and export the exact records the charts, briefing and agent work from."
        >
          {metrics.isLoading ? (
            <TableSkeleton />
          ) : (
            <DetailedDataTabs
              reorderRecommendations={metrics.reorderRecommendations}
              lowStockItems={metrics.lowStockItems}
              delayedPurchaseOrders={metrics.delayedPurchaseOrders}
              supplierPerformance={metrics.supplierPerformance}
              spendBySupplier={metrics.spendBySupplier}
              topDelayedSuppliers={metrics.topDelayedSuppliers}
            />
          )}
        </SectionShell>

        <SectionShell
          id="reports"
          index="05"
          eyebrow="Executive report generation"
          title="A report an executive can forward"
          description="The weekly operations report, generated on demand as PDF and Markdown."
        >
          <GenerateReportButton />
        </SectionShell>
      </main>

      <footer className="border-t border-hairline">
        <div className="mx-auto flex w-full max-w-[1320px] flex-wrap items-center justify-between gap-3 px-4 py-6 text-xs text-muted-foreground sm:px-6">
          <p>{DATA_MODE_LABEL[DATA_MODE].long}</p>
          <p className="figure">FastAPI · PostgreSQL · MCP · Next.js</p>
        </div>
      </footer>
    </>
  );
}
