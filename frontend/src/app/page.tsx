// The dashboard: one page, five views (Today, Risks, Analytics, Data,
// Reports) switched by the URL hash, with the agent available from any of
// them. Metrics are fetched once here and passed down, and every derived
// figure is computed from them on the client.
"use client";

import { motion } from "motion/react";
import { RotateCw } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Notice, Skeleton } from "@/components/ui/kit";
import { useDashboardMetrics } from "@/hooks/use-metrics";
import { ViewProvider, useView, type ViewId } from "@/hooks/use-view";
import { AuthGate } from "@/components/auth/auth-gate";
import { AgentProvider } from "@/components/agent/agent-context";
import { AppShell } from "@/components/shell/app-shell";
import { ViewHeader } from "@/components/shell/view-header";
import { TodayView } from "@/components/views/today-view";
import { RiskReviewSection } from "@/components/risk/risk-review-section";
import { ProcurementAnalytics } from "@/components/dashboard/procurement-analytics";
import { DetailedDataTabs } from "@/components/dashboard/detailed-data-tabs";
import { GenerateReportButton } from "@/components/dashboard/generate-report-button";
import { CommandMenu } from "@/components/shell/command-menu";
import type { DashboardMetrics } from "@/components/views/types";

// The dashboard only renders for an authenticated session; AuthGate shows
// the login screen otherwise. The server enforces this independently - the
// gate just avoids rendering a page whose every request would 401.
export default function DashboardPage() {
  return (
    <AuthGate>
      <AgentProvider>
        <ViewProvider>
          <Dashboard />
        </ViewProvider>
      </AgentProvider>
    </AuthGate>
  );
}

function Dashboard() {
  const metrics = useDashboardMetrics();
  const { view } = useView();

  return (
    <AppShell>
      {metrics.isError && (
        <Notice
          tone="error"
          title="Some figures couldn't be loaded"
          className="mb-6"
          action={
            <Button variant="outline" size="sm" onClick={metrics.retryFailed}>
              <RotateCw /> Retry
            </Button>
          }
        >
          Confirm the API is running and reachable. Anything that loaded is still shown.
        </Notice>
      )}
      {/* Keyed by view, so each view enters with a short rise. */}
      <motion.div
        key={view}
        initial={{ opacity: 0, y: 6 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.22, ease: [0.22, 1, 0.36, 1] }}
      >
        <ViewContent view={view} metrics={metrics} />
      </motion.div>
      <CommandMenu />
    </AppShell>
  );
}

function ViewContent({ view, metrics }: { view: ViewId; metrics: DashboardMetrics }) {
  switch (view) {
    case "today":
      return <TodayView metrics={metrics} />;
    case "risks":
      return <RiskReviewSection />;
    case "analytics":
      return (
        <>
          <ViewHeader
            title="Analytics"
            description="Which suppliers carry the money, which deliver on time, and where the two collide."
          />
          {metrics.isLoading ? (
            <ChartsSkeleton />
          ) : (
            <ProcurementAnalytics
              spendBySupplier={metrics.spendBySupplier}
              supplierPerformance={metrics.supplierPerformance}
              reorderRecommendations={metrics.reorderRecommendations}
              topDelayedSuppliers={metrics.topDelayedSuppliers}
            />
          )}
        </>
      );
    case "data":
      return (
        <>
          <ViewHeader
            title="Data"
            description="The exact rows behind every chart, briefing line and agent answer. Search, sort and export."
          />
          {metrics.isLoading ? (
            <Skeleton className="h-[420px] rounded-xl" />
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
        </>
      );
    case "reports":
      return (
        <>
          <ViewHeader title="Reports" description="The weekly operations report, generated on demand as PDF and Markdown." />
          <GenerateReportButton />
        </>
      );
  }
}

function ChartsSkeleton() {
  return (
    <div className="space-y-6" role="status" aria-label="Loading charts">
      <Skeleton className="h-[460px] rounded-xl" />
      <Skeleton className="h-[360px] rounded-xl" />
    </div>
  );
}
