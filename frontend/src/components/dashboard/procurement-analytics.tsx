// Procurement analytics: the supplier risk map first (where spend and
// unreliability meet), then the four top-10 rankings and the delay
// severity comparison. Every chart reads the metrics the page already has.
"use client";

import { Sparkles } from "lucide-react";
import { useAgent } from "@/components/agent/agent-context";
import { SupplierRiskMap, supplierRiskModel } from "./charts/supplier-risk-map";
import { TopNBarChart } from "./charts/top-n-bar-chart";
import { DelaySeverityChart } from "./charts/delay-severity-chart";
import { CHART_COLORS } from "@/lib/colors";
import { formatMoney, formatMoneyCompact, pluralize } from "@/lib/format";
import type { SupplierSpend, SupplierPerformance, ReorderRecommendation, TopDelayedSupplier } from "@/lib/types";

interface ProcurementAnalyticsProps {
  spendBySupplier: SupplierSpend[];
  supplierPerformance: SupplierPerformance[];
  reorderRecommendations: ReorderRecommendation[];
  topDelayedSuppliers: TopDelayedSupplier[];
}

function Panel({
  title,
  subtitle,
  children,
  className = "",
}: {
  title: string;
  subtitle?: React.ReactNode;
  children: React.ReactNode;
  className?: string;
}) {
  return (
    <figure className={`min-w-0 bg-surface p-5 sm:p-6 ${className}`}>
      <figcaption className="mb-4">
        <p className="text-sm font-semibold tracking-tight">{title}</p>
        {subtitle && <p className="mt-0.5 text-xs text-muted-foreground">{subtitle}</p>}
      </figcaption>
      {children}
    </figure>
  );
}

export function ProcurementAnalytics({
  spendBySupplier,
  supplierPerformance,
  reorderRecommendations,
  topDelayedSuppliers,
}: ProcurementAnalyticsProps) {
  const model = supplierRiskModel(supplierPerformance);
  const { ask, isPending } = useAgent();

  return (
    <div className="space-y-6">
      {/* Featured: the risk map with its reading beside it. */}
      <div className="grid grid-cols-1 overflow-hidden rounded-2xl border border-hairline bg-hairline gap-px lg:grid-cols-[minmax(0,8fr)_minmax(0,4fr)]">
        <Panel
          title="Supplier risk map"
          subtitle="Spend against delivered on-time rate · bubble size = delayed POs · dashed lines at the mean rate and median spend"
        >
          <SupplierRiskMap suppliers={supplierPerformance} />
        </Panel>
        <div className="flex flex-col bg-surface p-5 sm:p-6">
          <p className="eyebrow text-muted-foreground">Watch list</p>
          <p className="mt-2 figure text-[2.25rem] leading-none font-medium text-sev-critical">{model.watch.length}</p>
          <p className="mt-2 text-sm text-muted-foreground">
            {model.watch.length === 1 ? "supplier combines" : "suppliers combine"} above-median spend with a
            below-average on-time rate ({model.meanRate.toFixed(1)}%).
          </p>
          <ul className="mt-5 flex-1 space-y-0 overflow-y-auto">
            {model.watch
              .sort((a, b) => b.total_spend - a.total_spend)
              .map((s) => (
                <li key={s.supplier_name} className="flex items-baseline justify-between gap-3 border-t border-hairline py-2.5 text-sm">
                  <span className="min-w-0 truncate">{s.supplier_name}</span>
                  <span className="figure shrink-0 text-xs text-muted-foreground">
                    {formatMoneyCompact(s.total_spend)} · {s.on_time_delivery_rate.toFixed(0)}%
                  </span>
                </li>
              ))}
          </ul>
          {model.watch.length > 0 && (
            <button
              type="button"
              onClick={() =>
                ask(
                  `Compare delivery performance and open delayed purchase orders for ${model.watch
                    .map((s) => s.supplier_name)
                    .join(", ")}`,
                  { reveal: true }
                )
              }
              disabled={isPending}
              className="mt-4 inline-flex items-center justify-center gap-1.5 rounded-lg border border-hairline px-3 py-2 text-xs font-medium transition-colors hover:border-primary/40 hover:text-primary disabled:opacity-50"
            >
              <Sparkles className="size-3.5" /> Ask the agent about {model.watch.length === 1 ? "this supplier" : "these suppliers"}
            </button>
          )}
          {model.unrated > 0 && (
            <p className="mt-4 text-xs text-muted-foreground">
              {pluralize(model.unrated, "supplier")} with no deliveries yet {model.unrated === 1 ? "is" : "are"} not
              plotted - there is no on-time rate to place.
            </p>
          )}
        </div>
      </div>

      <div className="grid grid-cols-1 overflow-hidden rounded-2xl border border-hairline bg-hairline gap-px md:grid-cols-2">
        <Panel title="Spend by supplier" subtitle="Top 10 by total procurement spend">
          <TopNBarChart
            data={spendBySupplier.map((s) => ({ name: s.supplier_name, value: s.total_spend }))}
            color={CHART_COLORS.blue}
            valueLabel="Total spend"
            format={formatMoney}
            axisFormat={formatMoneyCompact}
          />
        </Panel>

        <Panel title="Delivered on-time rate" subtitle="Top 10 suppliers by share of delivered POs that arrived on time">
          <TopNBarChart
            data={supplierPerformance.map((s) => ({ name: s.supplier_name, value: s.on_time_delivery_rate }))}
            color={CHART_COLORS.green}
            valueLabel="On-time rate"
            format={(n) => `${n.toFixed(1)}%`}
            axisFormat={(n) => `${n}%`}
          />
        </Panel>

        <Panel title="Delayed purchase orders" subtitle="Top 10 suppliers by open delayed POs">
          <TopNBarChart
            data={supplierPerformance.map((s) => ({ name: s.supplier_name, value: s.delayed_purchase_orders }))}
            color={CHART_COLORS.magenta}
            valueLabel="Delayed POs"
          />
        </Panel>

        <Panel title="Inventory risk by item" subtitle="Top 10 items by recommended order quantity">
          <TopNBarChart
            // An item with no computable quantity has no bar, rather than a
            // bar of 0; the data-quality notice lists it.
            data={reorderRecommendations.flatMap((r) =>
              r.recommended_order_quantity === null ? [] : [{ name: r.item_name, value: r.recommended_order_quantity }]
            )}
            color={CHART_COLORS.yellow}
            valueLabel="Units to order"
          />
        </Panel>

        <Panel
          title="Top delayed suppliers"
          subtitle="Average against maximum days late, for the suppliers with the longest average delay"
          className="md:col-span-2"
        >
          <DelaySeverityChart data={topDelayedSuppliers} />
        </Panel>
      </div>
    </div>
  );
}
