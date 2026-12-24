// Supplier risk map: every supplier placed by delivered on-time rate (x)
// and total spend (y), sized by delayed purchase orders. The shaded corner
// is where money and unreliability meet - above-median spend with a
// below-average on-time rate. All three values come straight from
// /api/metrics/supplier-performance; the thresholds are computed from the
// same rows, not chosen by hand.
//
// Emphasis, not a rainbow: watch-list suppliers are the only coloured marks
// (and the only ones labelled); everyone else is grey context.
"use client";

import {
  CartesianGrid,
  LabelList,
  ReferenceArea,
  ReferenceLine,
  ResponsiveContainer,
  Scatter,
  ScatterChart,
  Tooltip,
  XAxis,
  YAxis,
  ZAxis,
} from "recharts";
import { formatMoney, formatMoneyCompact } from "@/lib/format";
import type { SupplierPerformance } from "@/lib/types";
import { AXIS_TICK, ChartEmpty, ChartTooltip, GRID_STROKE, LegendKey, truncateLabel } from "./chart-kit";

function median(values: number[]): number {
  if (values.length === 0) return 0;
  const sorted = [...values].sort((a, b) => a - b);
  const mid = Math.floor(sorted.length / 2);
  return sorted.length % 2 ? sorted[mid] : (sorted[mid - 1] + sorted[mid]) / 2;
}

export function supplierRiskModel(suppliers: SupplierPerformance[]) {
  // A supplier with nothing delivered has no on-time rate (its 0 means
  // unknown, appendix B), so it can't be placed on the x axis.
  const rated = suppliers.filter((s) => s.delivered_purchase_orders > 0);
  const meanRate = rated.length ? rated.reduce((s, x) => s + x.on_time_delivery_rate, 0) / rated.length : 0;
  const medianSpend = median(rated.map((s) => s.total_spend));
  const watch = rated.filter((s) => s.on_time_delivery_rate < meanRate && s.total_spend > medianSpend);
  return { rated, unrated: suppliers.length - rated.length, meanRate, medianSpend, watch };
}

export function SupplierRiskMap({ suppliers }: { suppliers: SupplierPerformance[] }) {
  const { rated, meanRate, medianSpend } = supplierRiskModel(suppliers);
  if (rated.length === 0) return <ChartEmpty message="No supplier has delivered anything yet." height={360} />;

  // Zoom the spend axis to the data (suppliers here differ by a fraction of
  // their spend; from $0 they'd sit on one line). The axis labels say where
  // it starts, so nothing is hidden.
  const minSpend = Math.min(...rated.map((s) => s.total_spend));
  const maxSpend = Math.max(...rated.map((s) => s.total_spend));
  // Round ticks (1, 2 or 5 x a power of ten) so the axis reads $1.2M, $1.4M…
  const raw = Math.max((maxSpend - minSpend) / 4, maxSpend * 0.01, 1);
  const pow = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 2, 5, 10].map((m) => m * pow).find((v) => v >= raw) ?? raw;
  const yDomain: [number, number] = [
    Math.max(0, Math.floor((minSpend - step * 0.25) / step) * step),
    Math.ceil((maxSpend + step * 0.25) / step) * step,
  ];
  const yTicks: number[] = [];
  for (let v = yDomain[0]; v <= yDomain[1] + step / 2; v += step) yTicks.push(v);
  const points = rated.map((s) => ({
    ...s,
    x: s.on_time_delivery_rate,
    y: s.total_spend,
    z: Math.max(s.delayed_purchase_orders, 1),
    watch: s.on_time_delivery_rate < meanRate && s.total_spend > medianSpend,
  }));
  const watch = points.filter((p) => p.watch);
  const others = points.filter((p) => !p.watch);

  const tooltip = ({ active, payload }: { active?: boolean; payload?: readonly { payload?: unknown }[] }) => {
    if (!active || !payload?.length) return null;
    const p = payload[0].payload as (typeof points)[number];
    return (
      <ChartTooltip
        title={p.supplier_name}
        rows={[
          { label: "Total spend", value: formatMoney(p.total_spend) },
          { label: "On-time (delivered)", value: `${p.on_time_delivery_rate.toFixed(1)}%` },
          { label: "Delayed POs", value: String(p.delayed_purchase_orders) },
          { label: "Total POs", value: String(p.total_purchase_orders) },
        ]}
        note={p.watch ? "On the watch list" : undefined}
      />
    );
  };

  return (
    <div>
      <div className="mb-3 flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-muted-foreground">
        <LegendKey shape="dot" color="var(--sev-critical)">
          Watch list
        </LegendKey>
        <LegendKey shape="dot" color="var(--sev-low)">
          Other suppliers
        </LegendKey>
        <LegendKey shape="dash" color="var(--muted-foreground)">
          Mean rate / median spend
        </LegendKey>
        <span>Bubble size = delayed POs</span>
      </div>
      <ResponsiveContainer width="100%" height={380}>
        <ScatterChart margin={{ top: 12, right: 20, bottom: 24, left: 4 }}>
          <CartesianGrid stroke={GRID_STROKE} />
          <ReferenceArea
            x1={0}
            x2={meanRate}
            y1={medianSpend}
            y2={yDomain[1]}
            fill="var(--sev-critical)"
            fillOpacity={0.05}
            stroke="none"
            label={{
              value: "High spend, below-average on-time",
              position: "insideTopLeft",
              fill: "var(--muted-foreground)",
              fontSize: 11,
            }}
          />
          <ReferenceLine x={meanRate} stroke="var(--muted-foreground)" strokeDasharray="4 4" strokeOpacity={0.55} />
          <ReferenceLine y={medianSpend} stroke="var(--muted-foreground)" strokeDasharray="4 4" strokeOpacity={0.55} />
          <XAxis
            type="number"
            dataKey="x"
            domain={[0, 100]}
            tick={AXIS_TICK}
            axisLine={{ stroke: "var(--border)" }}
            tickLine={false}
            tickFormatter={(v: number) => `${v}%`}
            label={{ value: "Delivered on-time rate", position: "insideBottom", offset: -14, fill: "var(--muted-foreground)", fontSize: 11 }}
          />
          <YAxis
            type="number"
            dataKey="y"
            domain={yDomain}
            ticks={yTicks}
            allowDataOverflow
            tick={AXIS_TICK}
            axisLine={false}
            tickLine={false}
            width={56}
            tickFormatter={(v: number) => formatMoneyCompact(v)}
          />
          <ZAxis type="number" dataKey="z" range={[70, 520]} />
          <Tooltip cursor={{ stroke: "var(--border)" }} content={tooltip} />
          <Scatter name="Other suppliers" data={others} fill="var(--sev-low)" fillOpacity={0.55} stroke="var(--surface)" strokeWidth={2} isAnimationActive={false} />
          <Scatter name="Watch list" data={watch} fill="var(--sev-critical)" fillOpacity={0.85} stroke="var(--surface)" strokeWidth={2} isAnimationActive={false}>
            <LabelList
              dataKey="supplier_name"
              position="right"
              offset={10}
              formatter={(v: unknown) => truncateLabel(String(v), 22)}
              style={{ fontSize: 11, fill: "var(--foreground)" }}
            />
          </Scatter>
        </ScatterChart>
      </ResponsiveContainer>
    </div>
  );
}
