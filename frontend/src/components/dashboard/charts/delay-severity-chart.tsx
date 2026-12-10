// The one grouped chart on the dashboard: average vs. max days delayed,
// per supplier, shown as two bars side by side instead of two separate
// charts you'd otherwise have to mentally cross-reference.
"use client";

import { ResponsiveContainer, BarChart, Bar, XAxis, YAxis, Tooltip, Legend, CartesianGrid } from "recharts";
import type { TopDelayedSupplier } from "@/lib/types";
import { CHART_COLORS } from "@/lib/colors";
import { AXIS_TICK, ChartEmpty, ChartTooltip, GRID_STROKE, truncateLabel } from "./chart-kit";

export function DelaySeverityChart({ data }: { data: TopDelayedSupplier[] }) {
  if (data.length === 0) return <ChartEmpty message="No delayed suppliers." />;

  const chartData = data.map((s) => ({
    name: s.supplier_name,
    "Average Days Delayed": s.average_days_delayed,
    "Max Days Delayed": s.max_days_delayed,
    count: s.delayed_po_count,
  }));

  return (
    <ResponsiveContainer width="100%" height={300}>
      <BarChart data={chartData} margin={{ top: 8, right: 8, bottom: 0, left: -12 }} barGap={3}>
        <CartesianGrid stroke={GRID_STROKE} vertical={false} />
        <XAxis
          dataKey="name"
          tick={AXIS_TICK}
          axisLine={false}
          tickLine={false}
          interval={0}
          tickFormatter={(v: string) => truncateLabel(v, 14)}
        />
        <YAxis tick={AXIS_TICK} axisLine={false} tickLine={false} />
        <Tooltip
          cursor={{ fill: "var(--muted)", opacity: 0.6 }}
          content={({ active, payload }) =>
            active && payload?.length ? (
              <ChartTooltip
                title={String(payload[0].payload.name)}
                rows={[
                  {
                    label: "Average days late",
                    value: String(payload[0].payload["Average Days Delayed"]),
                    color: CHART_COLORS.aqua,
                  },
                  { label: "Max days late", value: String(payload[0].payload["Max Days Delayed"]), color: CHART_COLORS.orange },
                  { label: "Delayed POs", value: String(payload[0].payload.count) },
                ]}
              />
            ) : null
          }
        />
        <Legend iconType="circle" iconSize={8} wrapperStyle={{ fontSize: 12, color: "var(--muted-foreground)", paddingTop: 8 }} />
        <Bar dataKey="Average Days Delayed" fill={CHART_COLORS.aqua} radius={[3, 3, 0, 0]} maxBarSize={28} />
        <Bar dataKey="Max Days Delayed" fill={CHART_COLORS.orange} radius={[3, 3, 0, 0]} maxBarSize={28} />
      </BarChart>
    </ResponsiveContainer>
  );
}
