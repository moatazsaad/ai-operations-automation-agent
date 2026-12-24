// Procurement analytics: where spend and unreliability meet (the risk map
// and its watch list), every supplier side by side (the scorecard), how late
// the worst suppliers run (the dumbbell), and which items are short and by
// how much (stock position). Every chart reads metrics the page already has.
"use client";

import { ArrowRight } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Panel } from "@/components/ui/kit";
import { AgentMark } from "@/components/agent/agent-mark";
import { useAgent } from "@/components/agent/agent-context";
import { useView } from "@/hooks/use-view";
import { SupplierRiskMap, supplierRiskModel } from "./charts/supplier-risk-map";
import { SupplierScorecard } from "./charts/supplier-scorecard";
import { DelayDumbbell } from "./charts/delay-dumbbell";
import { StockPosition } from "./charts/stock-position";
import { formatMoneyCompact, pluralize } from "@/lib/format";
import type { SupplierSpend, SupplierPerformance, ReorderRecommendation, TopDelayedSupplier } from "@/lib/types";

interface ProcurementAnalyticsProps {
  spendBySupplier: SupplierSpend[];
  supplierPerformance: SupplierPerformance[];
  reorderRecommendations: ReorderRecommendation[];
  topDelayedSuppliers: TopDelayedSupplier[];
}

export function ProcurementAnalytics({
  supplierPerformance,
  reorderRecommendations,
  topDelayedSuppliers,
}: ProcurementAnalyticsProps) {
  const model = supplierRiskModel(supplierPerformance);
  const watchNames = new Set(model.watch.map((s) => s.supplier_name));
  const { ask, isPending } = useAgent();
  const { navigate } = useView();

  return (
    <div className="space-y-6">
      <div className="panel grid grid-cols-1 overflow-hidden @4xl:grid-cols-[minmax(0,1fr)_300px]">
        <figure className="min-w-0 p-5 sm:p-6">
          <figcaption className="mb-4">
            <h2 className="text-[0.9375rem] font-semibold tracking-[-0.01em]">Supplier risk map</h2>
            <p className="mt-0.5 text-[0.8125rem] text-muted-foreground">
              Spend against delivered on-time rate. The shaded corner is high spend with a below-average rate.
            </p>
          </figcaption>
          <SupplierRiskMap suppliers={supplierPerformance} />
        </figure>
        <aside aria-labelledby="watch-title" className="flex flex-col border-t border-hairline bg-sunken/50 p-5 @4xl:border-t-0 @4xl:border-l sm:p-6">
          <h3 id="watch-title" className="text-[0.8125rem] text-muted-foreground">
            Watch list
          </h3>
          <p className="mt-1 text-[2.5rem] leading-none font-semibold tracking-[-0.03em]">{model.watch.length}</p>
          <p className="mt-2 text-[0.8125rem] leading-relaxed text-muted-foreground text-pretty">
            {model.watch.length === 1 ? "supplier combines" : "suppliers combine"} above-median spend with an on-time rate
            below the {model.meanRate.toFixed(1)}% average.
          </p>
          <ul className="mt-4 flex-1 divide-y divide-hairline border-y border-hairline">
            {[...model.watch]
              .sort((a, b) => b.total_spend - a.total_spend)
              .map((s) => (
                <li key={s.supplier_name} className="flex items-baseline justify-between gap-3 py-2.5 text-[0.8125rem]">
                  <span className="flex min-w-0 items-center gap-2">
                    <span aria-hidden="true" className="size-1.5 shrink-0 rounded-full bg-sev-critical" />
                    <span className="truncate font-medium">{s.supplier_name}</span>
                  </span>
                  <span className="tabular shrink-0 text-xs text-muted-foreground">
                    {formatMoneyCompact(s.total_spend)} · {s.on_time_delivery_rate.toFixed(0)}%
                  </span>
                </li>
              ))}
            {model.watch.length === 0 && <li className="py-3 text-[0.8125rem] text-muted-foreground">Nobody on the watch list.</li>}
          </ul>
          {model.watch.length > 0 && (
            <Button
              variant="outline"
              size="sm"
              className="mt-4 w-full"
              disabled={isPending}
              onClick={() =>
                ask(
                  `Compare delivery performance and open delayed purchase orders for ${model.watch.map((s) => s.supplier_name).join(", ")}`,
                  { reveal: true }
                )
              }
            >
              <AgentMark size="sm" className="-ml-1 size-5 rounded-[5px]" /> Ask the agent to compare them
            </Button>
          )}
          {model.unrated > 0 && (
            <p className="mt-3 text-xs text-muted-foreground">
              {pluralize(model.unrated, "supplier")} with nothing delivered yet {model.unrated === 1 ? "is" : "are"} not
              plotted - there&apos;s no on-time rate to place.
            </p>
          )}
        </aside>
      </div>

      <Panel
        id="scorecard"
        title="Supplier scorecard"
        description="Every supplier, sortable. Spend share is of total procurement spend; on-time counts delivered POs only."
        actions={
          <Button variant="ghost" size="sm" onClick={() => navigate("data")}>
            Raw tables <ArrowRight />
          </Button>
        }
      >
        <SupplierScorecard suppliers={supplierPerformance} watch={watchNames} />
      </Panel>

      <div className="grid grid-cols-1 items-start gap-6 @5xl:grid-cols-2">
        <Panel id="delays" title="How late the worst suppliers run" description="Suppliers with the longest average delay, by days past the expected date." bodyClassName="px-5 pb-5">
          <DelayDumbbell data={topDelayedSuppliers} />
        </Panel>
        <Panel id="stock" title="Stock position" description="Items below their reorder point, most depleted first." bodyClassName="px-5 pb-5">
          <StockPosition items={reorderRecommendations} />
        </Panel>
      </div>
    </div>
  );
}
