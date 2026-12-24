// The five headline figures, in one strip. Each carries the context that
// makes it actionable and, where the shape of the data matters, a small
// figure of it. Every number is computed from the metrics the page already
// fetched - nothing is estimated.
"use client";

import { motion } from "motion/react";
import { AnimatedCounter } from "./animated-counter";
import { formatMoney, formatMoneyCompact, pluralize } from "@/lib/format";
import { computeKpis, formatPercent, type DashboardData } from "@/lib/derive-dashboard-text";
import { cn } from "@/lib/utils";

export function KpiPanel({ data }: { data: DashboardData }) {
  const kpis = computeKpis(data);

  // Spend concentration: the server sorts spend descending, so the first
  // five rows are the five largest suppliers.
  const top5 = data.spendBySupplier.slice(0, 5);
  const top5Share = kpis.totalSpend > 0 ? (top5.reduce((s, x) => s + x.total_spend, 0) / kpis.totalSpend) * 100 : 0;

  const delayedSuppliers = new Set(data.delayedPurchaseOrders.map((o) => o.supplier_name)).size;
  const stockouts = data.lowStockItems.filter((i) => i.current_stock === 0).length;
  const unitsToOrder = data.reorderRecommendations.reduce((s, r) => s + (r.recommended_order_quantity ?? 0), 0);
  const uncomputable = data.reorderRecommendations.filter((r) => r.recommended_order_quantity === null).length;

  // Per-supplier on-time rates, for the strip. A supplier with nothing
  // delivered has no rate to show (its 0 means "unknown", appendix B), so
  // it's left off the strip - it still counts in the headline mean.
  const rated = data.supplierPerformance.filter((s) => s.delivered_purchase_orders > 0);

  return (
    <section aria-label="Headline figures" className="panel overflow-hidden">
      {/* gap-px over a hairline background draws the dividers between cells
          at every width without per-cell border rules. */}
      <dl className="grid grid-cols-2 gap-px bg-hairline @3xl:grid-cols-6 @5xl:grid-cols-[1.3fr_1.3fr_1fr_1fr_1fr]">
        <Cell
          className="col-span-2 @3xl:col-span-3 @5xl:col-span-1"
          label="Procurement spend"
          value={<AnimatedCounter value={kpis.totalSpend} formatter={formatMoneyCompact} />}
          title={formatMoney(kpis.totalSpend)}
          context={`across ${pluralize(data.spendBySupplier.length, "supplier")}`}
        >
          <ConcentrationBar shares={top5.map((s) => ({ name: s.supplier_name, value: s.total_spend }))} total={kpis.totalSpend} />
          <p className="mt-2 text-xs text-muted-foreground">
            Top 5 suppliers hold <span className="tabular font-medium text-foreground">{top5Share.toFixed(1)}%</span>
          </p>
        </Cell>

        <Cell
          className="col-span-2 @3xl:col-span-3 @5xl:col-span-1"
          label="On-time delivery"
          value={<AnimatedCounter value={kpis.avgOnTime} formatter={formatPercent} />}
          context="mean of per-supplier delivered rates"
        >
          <RateStrip rates={rated.map((s) => ({ name: s.supplier_name, rate: s.on_time_delivery_rate }))} mean={kpis.avgOnTime} />
        </Cell>

        <Cell
          className="@3xl:col-span-2 @5xl:col-span-1"
          label="Delayed POs"
          value={<AnimatedCounter value={kpis.delayedPoCount} />}
          context={`with ${pluralize(delayedSuppliers, "supplier")}`}
          tone={kpis.delayedPoCount > 0 ? "risk" : undefined}
        />

        <Cell
          className="@3xl:col-span-2 @5xl:col-span-1"
          label="Below reorder point"
          value={<AnimatedCounter value={kpis.lowStockCount} />}
          context={stockouts > 0 ? `${stockouts} at zero stock` : "items under their reorder point"}
          tone={kpis.lowStockCount > 0 ? "warn" : undefined}
        />

        <Cell
          className="col-span-2 @3xl:col-span-2 @5xl:col-span-1"
          label="Items to reorder"
          value={<AnimatedCounter value={kpis.reorderCount} />}
          context={
            uncomputable > 0
              ? `${unitsToOrder.toLocaleString("en-US")} units · ${uncomputable} need safety stock`
              : `${unitsToOrder.toLocaleString("en-US")} units suggested`
          }
        />
      </dl>
    </section>
  );
}

function Cell({
  label,
  value,
  context,
  title,
  tone,
  className,
  children,
}: {
  label: string;
  value: React.ReactNode;
  context: string;
  title?: string;
  tone?: "risk" | "warn";
  className?: string;
  children?: React.ReactNode;
}) {
  return (
    <div className={cn("flex flex-col bg-surface px-5 py-4", className)}>
      <dt className="flex items-center gap-1.5 text-[0.8125rem] text-muted-foreground">
        {tone && (
          <span
            aria-hidden="true"
            className={cn("size-1.5 rounded-full", tone === "risk" ? "bg-sev-critical" : "bg-sev-medium")}
          />
        )}
        {label}
      </dt>
      <dd className="mt-2 flex flex-1 flex-col">
        <span className="block text-[1.75rem] leading-none font-semibold tracking-[-0.03em]" title={title}>
          {value}
        </span>
        <span className="mt-1.5 block text-xs text-muted-foreground">{context}</span>
        {children && <div className="mt-auto pt-4">{children}</div>}
      </dd>
    </div>
  );
}

// Five segments for the five largest suppliers, then the rest. A thin
// segmented bar: one whole split into parts, so no text inside it.
function ConcentrationBar({ shares, total }: { shares: { name: string; value: number }[]; total: number }) {
  if (total <= 0) return null;
  const opacities = [1, 0.8, 0.62, 0.46, 0.32];
  const label = shares.map((s) => `${s.name} ${((s.value / total) * 100).toFixed(1)}%`).join(", ");
  return (
    <div className="flex h-2 w-full gap-[2px] overflow-hidden rounded-full" role="img" aria-label={`Largest suppliers' share of spend: ${label}`}>
      {shares.map((s, i) => (
        <motion.span
          key={s.name}
          title={`${s.name}: ${((s.value / total) * 100).toFixed(1)}%`}
          className="h-full bg-series-1"
          style={{ opacity: opacities[i] }}
          initial={{ width: 0 }}
          animate={{ width: `${(s.value / total) * 100}%` }}
          transition={{ duration: 0.7, delay: 0.1 + i * 0.04, ease: [0.22, 1, 0.36, 1] }}
        />
      ))}
      <span className="h-full flex-1 bg-muted" />
    </div>
  );
}

// Each supplier's delivered on-time rate as a tick on a 0-100 scale, with
// the headline mean marked - shows the spread, not just the average.
function RateStrip({ rates, mean }: { rates: { name: string; rate: number }[]; mean: number }) {
  if (rates.length === 0) return null;
  const clamp = (n: number) => Math.min(Math.max(n, 0), 100);
  return (
    <div>
      <div
        className="relative h-4"
        role="img"
        aria-label={`Delivered on-time rate of ${rates.length} suppliers on a 0 to 100 percent scale; mean ${mean.toFixed(1)}%`}
      >
        <div className="absolute inset-x-0 top-1/2 h-px bg-border" />
        {rates.map((r) => (
          <span
            key={r.name}
            title={`${r.name}: ${r.rate.toFixed(1)}%`}
            className="absolute top-1/2 h-3 w-[2px] -translate-y-1/2 rounded-full bg-series-1/70"
            style={{ left: `calc(${clamp(r.rate)}% - 1px)` }}
          />
        ))}
        <span
          className="absolute -top-0.5 h-5 w-[2px] rounded-full bg-foreground"
          style={{ left: `calc(${clamp(mean)}% - 1px)` }}
          title={`Mean ${mean.toFixed(2)}%`}
        />
      </div>
      <div className="tabular mt-1 flex justify-between text-[0.6875rem] text-muted-foreground">
        <span>0%</span>
        <span>{pluralize(rates.length, "supplier")} · mean marked</span>
        <span>100%</span>
      </div>
    </div>
  );
}
