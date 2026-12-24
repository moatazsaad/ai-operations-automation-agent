// Shared chart pieces: axes, grid and tooltip follow the theme tokens, so
// every chart reads as part of one system in light and dark mode. Text
// always wears text tokens; colour lives on the marks and legend keys.
"use client";

import { cn } from "@/lib/utils";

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
export function ChartTooltip({ title, rows, note }: { title: string; rows: TooltipRow[]; note?: string }) {
  return (
    <div className="min-w-48 rounded-lg border border-hairline bg-popover px-3 py-2.5 text-xs shadow-(--pop-shadow)">
      <p className="mb-2 font-medium text-foreground">{title}</p>
      <dl className="space-y-1">
        {rows.map((row) => (
          <div key={row.label} className="flex items-center justify-between gap-6">
            <dt className="flex items-center gap-1.5 text-muted-foreground">
              {row.color && <span className="size-2 rounded-full" style={{ background: row.color }} />}
              {row.label}
            </dt>
            <dd className="tabular font-medium text-foreground">{row.value}</dd>
          </div>
        ))}
      </dl>
      {note && <p className="mt-2 border-t border-hairline pt-1.5 text-muted-foreground">{note}</p>}
    </div>
  );
}

/** A legend entry: a coloured key beside text in the text colour. */
export function LegendKey({
  shape,
  color,
  children,
}: {
  shape: "dot" | "bar" | "dash" | "tick" | "outline" | "hatch";
  color: string;
  children: React.ReactNode;
}) {
  return (
    <span className="inline-flex items-center gap-1.5">
      <span
        aria-hidden="true"
        className={cn(
          shape === "dot" && "size-2.5 rounded-full",
          shape === "bar" && "h-2.5 w-3 rounded-[2px]",
          shape === "dash" && "h-0 w-3.5 border-t-[1.5px] border-dashed",
          shape === "tick" && "h-3 w-[2px] rounded-full",
          shape === "outline" && "h-2.5 w-3 rounded-[2px] border border-dashed",
          shape === "hatch" && "h-2.5 w-3 rounded-[2px]"
        )}
        style={
          shape === "dash" || shape === "outline"
            ? { borderColor: color }
            : shape === "hatch"
              ? { backgroundImage: `repeating-linear-gradient(135deg, ${color} 0 1.5px, transparent 1.5px 4px)` }
              : { background: color }
        }
      />
      {children}
    </span>
  );
}

export function ChartEmpty({ message, height = 240 }: { message: string; height?: number }) {
  return (
    <div
      className="flex items-center justify-center rounded-lg border border-dashed border-border text-sm text-muted-foreground"
      style={{ height }}
    >
      {message}
    </div>
  );
}
