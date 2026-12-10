// The executive instrument panel: five headline figures in one surface,
// each with the context that makes it actionable and, where the shape of
// the data matters, a small visual of it. Every number is computed from the
// metrics the page already fetched - nothing is estimated.
"use client";

import { motion } from "motion/react";
import { AnimatedCounter } from "./animated-counter";
import { formatMoney, formatMoneyCompact, pluralize } from "@/lib/format";
import { computeKpis, formatPercent, type DashboardData } from "@/lib/derive-dashboard-text";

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
    <div className="overflow-hidden rounded-2xl border border-hairline bg-surface">
      {/* gap-px over a hairline background draws the dividers between cells
          at every breakpoint without per-cell border rules. */}
      <dl className="grid grid-cols-2 gap-px bg-hairline lg:grid-cols-[1.35fr_1.25fr_1fr_1fr_1fr]">
        <Cell
          className="col-span-2 lg:col-span-1"
          label="Total procurement spend"
          value={<AnimatedCounter value={kpis.totalSpend} formatter={formatMoneyCompact} />}
          title={formatMoney(kpis.totalSpend)}
          context={`across ${pluralize(data.spendBySupplier.length, "supplier")}`}
          index={0}
        >
          <ConcentrationBar shares={top5.map((s) => ({ name: s.supplier_name, value: s.total_spend }))} total={kpis.totalSpend} />
          <p className="mt-1.5 text-[0.6875rem] text-muted-foreground">
            Top 5 suppliers hold <span className="figure text-foreground">{top5Share.toFixed(1)}%</span> of spend
          </p>
        </Cell>

        <Cell
          className="col-span-2 lg:col-span-1"
          label="Avg delivered on-time"
          value={<AnimatedCounter value={kpis.avgOnTime} formatter={formatPercent} />}
          context="mean of per-supplier rates"
          index={1}
        >
          <RateStrip rates={rated.map((s) => ({ name: s.supplier_name, rate: s.on_time_delivery_rate }))} mean={kpis.avgOnTime} />
        </Cell>

        <Cell
          label="Delayed POs"
          value={<AnimatedCounter value={kpis.delayedPoCount} />}
          context={`across ${pluralize(delayedSuppliers, "supplier")}`}
          tone={kpis.delayedPoCount > 0 ? "risk" : undefined}
          index={2}
        />

        <Cell
          label="Low-stock items"
          value={<AnimatedCounter value={kpis.lowStockCount} />}
          context={stockouts > 0 ? `${stockouts} at zero stock` : "below reorder point"}
          tone={kpis.lowStockCount > 0 ? "warn" : undefined}
          index={3}
        />

        <Cell
          className="col-span-2 lg:col-span-1"
          label="Items to reorder"
          value={<AnimatedCounter value={kpis.reorderCount} />}
          context={
            uncomputable > 0
              ? `${unitsToOrder.toLocaleString("en-US")} units · ${uncomputable} need safety stock`
              : `${unitsToOrder.toLocaleString("en-US")} units to order`
          }
          index={4}
        />
      </dl>
    </div>
  );
}

function Cell({
  label,
  value,
  context,
  title,
  tone,
  className = "",
  index,
  children,
}: {
  label: string;
  value: React.ReactNode;
  context: string;
  title?: string;
  tone?: "risk" | "warn";
  className?: string;
  index: number;
  children?: React.ReactNode;
}) {
  return (
    <motion.div
      initial={{ opacity: 0, y: 8 }}
      whileInView={{ opacity: 1, y: 0 }}
      viewport={{ once: true }}
      transition={{ delay: index * 0.06, duration: 0.4 }}
      className={`relative bg-surface p-5 sm:p-6 ${className}`}
    >
      <dt className="eyebrow flex items-center gap-2 text-muted-foreground">
        {tone && (
          <span aria-hidden="true" className={`size-1.5 rounded-full ${tone === "risk" ? "bg-sev-critical" : "bg-sev-medium"}`} />
        )}
        {label}
      </dt>
      <dd className="mt-3">
        <span className="figure block text-[2rem] leading-none font-medium sm:text-[2.25rem]" title={title}>
          {value}
        </span>
        <span className="mt-2 block text-xs text-muted-foreground">{context}</span>
        {children && <div className="mt-4">{children}</div>}
      </dd>
    </motion.div>
  );
}

// Five segments for the five largest suppliers, then the rest.
function ConcentrationBar({ shares, total }: { shares: { name: string; value: number }[]; total: number }) {
  if (total <= 0) return null;
  const rest = Math.max(total - shares.reduce((s, x) => s + x.value, 0), 0);
  const opacities = [1, 0.78, 0.6, 0.45, 0.32];
  return (
    <div className="flex h-2 w-full gap-0.5 overflow-hidden rounded-full" role="img" aria-label="Spend share of the five largest suppliers">
      {shares.map((s, i) => (
        <motion.span
          key={s.name}
          title={`${s.name}: ${((s.value / total) * 100).toFixed(1)}%`}
          className="h-full bg-primary"
          style={{ opacity: opacities[i] }}
          initial={{ width: 0 }}
          whileInView={{ width: `${(s.value / total) * 100}%` }}
          viewport={{ once: true }}
          transition={{ duration: 0.8, delay: 0.2 + i * 0.05, ease: [0.22, 1, 0.36, 1] }}
        />
      ))}
      <span className="h-full flex-1 bg-muted" style={{ minWidth: rest > 0 ? 4 : 0 }} />
    </div>
  );
}

// Each supplier's delivered on-time rate as a tick on a 0-100 scale, with
// the headline mean marked - shows spread, not just the average.
function RateStrip({ rates, mean }: { rates: { name: string; rate: number }[]; mean: number }) {
  if (rates.length === 0) return null;
  return (
    <div>
      <div className="relative h-6" role="img" aria-label={`On-time rate of ${rates.length} suppliers, 0 to 100 percent`}>
        <div className="absolute inset-x-0 top-1/2 h-px bg-hairline" />
        {rates.map((r) => (
          <span
            key={r.name}
            title={`${r.name}: ${r.rate.toFixed(1)}%`}
            className="absolute top-1/2 h-3.5 w-[2px] -translate-y-1/2 rounded-full bg-positive/70"
            style={{ left: `calc(${Math.min(Math.max(r.rate, 0), 100)}% - 1px)` }}
          />
        ))}
        <span
          className="absolute -top-0.5 h-7 w-px bg-foreground"
          style={{ left: `${Math.min(Math.max(mean, 0), 100)}%` }}
          title={`Mean ${mean.toFixed(2)}%`}
        />
      </div>
      <div className="figure mt-1 flex justify-between text-[0.625rem] text-muted-foreground">
        <span>0%</span>
        <span>{pluralize(rates.length, "supplier")}</span>
        <span>100%</span>
      </div>
    </div>
  );
}
