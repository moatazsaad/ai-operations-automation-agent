// Shared chart styling: axes, grid and tooltip follow the theme tokens, so
// every chart reads as part of one system in light and dark mode.
"use client";

export const AXIS_TICK = { fontSize: 11, fill: "var(--muted-foreground)" } as const;
export const GRID_STROKE = "var(--hairline)";

export function truncateLabel(value: string, max = 18): string {
  return value.length > max ? `${value.slice(0, max - 1)}…` : value;
}

interface TooltipRow {
  label: string;
  value: string;
  color?: string;
}

// Recharts passes its own props to `content`; each chart maps its payload
// to rows so the tooltip shows formatted values, not raw numbers.
export function ChartTooltip({ title, rows }: { title: string; rows: TooltipRow[] }) {
  return (
    <div className="min-w-44 rounded-lg border border-hairline bg-popover/95 px-3 py-2 text-xs shadow-lg backdrop-blur">
      <p className="mb-1.5 font-medium text-foreground">{title}</p>
      <dl className="space-y-1">
        {rows.map((row) => (
          <div key={row.label} className="flex items-center justify-between gap-4">
            <dt className="flex items-center gap-1.5 text-muted-foreground">
              {row.color && <span className="size-2 rounded-sm" style={{ background: row.color }} />}
              {row.label}
            </dt>
            <dd className="figure text-foreground">{row.value}</dd>
          </div>
        ))}
      </dl>
    </div>
  );
}

// A single-line category tick. Recharts' default tick wraps long names onto
// two lines; this truncates instead and keeps the full name in a tooltip.
export function CategoryTick({
  x,
  y,
  payload,
  max = 20,
}: {
  x?: number | string;
  y?: number | string;
  payload?: { value: string };
  max?: number;
}) {
  const value = String(payload?.value ?? "");
  return (
    <text x={x} y={y} dy={4} textAnchor="end" fontSize={11} fill="var(--muted-foreground)">
      <title>{value}</title>
      {truncateLabel(value, max)}
    </text>
  );
}

export function ChartEmpty({ message, height = 280 }: { message: string; height?: number }) {
  return (
    <div
      className="flex items-center justify-center rounded-lg border border-dashed border-hairline text-sm text-muted-foreground"
      style={{ height }}
    >
      {message}
    </div>
  );
}
