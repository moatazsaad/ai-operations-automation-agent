// Reusable horizontal bar chart for "top N, sorted, single series" data -
// 4 of the charts on this dashboard (spend, on-time rate, delayed POs,
// inventory risk) are this exact shape and only differ in data/color/title,
// so one parameterized component replaces 4 near-identical ones.
"use client";

import { ResponsiveContainer, BarChart, Bar, XAxis, YAxis, Tooltip, CartesianGrid } from "recharts";
import { AXIS_TICK, CategoryTick, ChartEmpty, ChartTooltip, GRID_STROKE } from "./chart-kit";

interface TopNBarChartProps {
  // Each row is a plain {name, value} pair - callers reshape their raw API
  // data into this before rendering, so this component knows nothing about
  // suppliers/items/spend specifically.
  data: { name: string; value: number }[];
  color: string;
  topN?: number;
  valueLabel: string;
  format?: (n: number) => string;
  axisFormat?: (n: number) => string;
}

export function TopNBarChart({ data, color, topN = 10, valueLabel, format, axisFormat }: TopNBarChartProps) {
  const sorted = [...data].sort((a, b) => b.value - a.value).slice(0, topN);
  const fmt = format ?? ((n: number) => n.toLocaleString("en-US"));

  if (sorted.length === 0) return <ChartEmpty message="No data to chart." />;

  return (
    <ResponsiveContainer width="100%" height={Math.max(sorted.length * 28 + 40, 160)}>
      <BarChart data={sorted} layout="vertical" margin={{ top: 4, right: 12, bottom: 4, left: 4 }} barCategoryGap={6}>
        <CartesianGrid stroke={GRID_STROKE} horizontal={false} />
        <XAxis type="number" tick={AXIS_TICK} axisLine={false} tickLine={false} tickFormatter={axisFormat ?? fmt} />
        <YAxis
          type="category"
          dataKey="name"
          width={136}
          tick={<CategoryTick />}
          axisLine={false}
          tickLine={false}
          interval={0}
        />
        <Tooltip
          cursor={{ fill: "var(--muted)", opacity: 0.6 }}
          content={({ active, payload }) =>
            active && payload?.length ? (
              <ChartTooltip
                title={String(payload[0].payload.name)}
                rows={[{ label: valueLabel, value: fmt(Number(payload[0].value)), color }]}
              />
            ) : null
          }
        />
        <Bar dataKey="value" fill={color} radius={[0, 3, 3, 0]} maxBarSize={18} />
      </BarChart>
    </ResponsiveContainer>
  );
}
