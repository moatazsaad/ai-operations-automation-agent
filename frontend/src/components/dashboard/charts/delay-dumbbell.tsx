// Average against maximum days late, per supplier, as a dumbbell: two dots
// on one shared axis joined by the spread between them. A grouped bar chart
// draws two big blocks for what is really a range. Both values are labelled
// directly (the orange key is below 3:1 on paper, so it never carries a
// value alone), and the Data view has the table.
"use client";

import type { TopDelayedSupplier } from "@/lib/types";
import { ChartEmpty, LegendKey } from "./chart-kit";

function niceMax(value: number): number {
  const step = value > 200 ? 100 : value > 50 ? 50 : 10;
  return Math.ceil(value / step) * step;
}

export function DelayDumbbell({ data }: { data: TopDelayedSupplier[] }) {
  if (data.length === 0) return <ChartEmpty message="No delayed suppliers." height={200} />;

  const max = niceMax(Math.max(...data.map((d) => d.max_days_delayed), 1));
  const ticks = Array.from({ length: 5 }, (_, i) => Math.round((max / 4) * i));
  const pct = (v: number) => `${(v / max) * 100}%`;

  return (
    <div>
      <div className="mb-4 flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted-foreground">
        <LegendKey shape="dot" color="var(--series-1)">
          Average days late
        </LegendKey>
        <LegendKey shape="dot" color="var(--series-2)">
          Maximum days late
        </LegendKey>
      </div>
      <ul className="space-y-1">
        {data.map((d) => (
          <li
            key={d.supplier_name}
            className="grid grid-cols-[minmax(0,9.5rem)_minmax(0,1fr)] items-center gap-4 rounded-md py-1.5 @md:grid-cols-[minmax(0,12rem)_minmax(0,1fr)]"
          >
            <div className="min-w-0">
              <p className="truncate text-[0.8125rem] font-medium" title={d.supplier_name}>
                {d.supplier_name}
              </p>
              <p className="tabular text-[0.6875rem] text-muted-foreground">{d.delayed_po_count} delayed POs</p>
            </div>
            <div
              className="relative h-8"
              role="img"
              aria-label={`${d.supplier_name}: ${d.average_days_delayed} days late on average, ${d.max_days_delayed} at most, across ${d.delayed_po_count} delayed POs`}
            >
              {ticks.map((t) => (
                <span key={t} aria-hidden="true" className="absolute inset-y-0 w-px bg-hairline" style={{ left: pct(t) }} />
              ))}
              <span
                aria-hidden="true"
                className="absolute top-1/2 h-[2px] -translate-y-1/2 rounded-full bg-border"
                style={{ left: pct(d.average_days_delayed), width: `calc(${pct(d.max_days_delayed - d.average_days_delayed)})` }}
              />
              <Dot at={pct(d.average_days_delayed)} color="var(--series-1)" label={String(d.average_days_delayed)} side="left" />
              <Dot at={pct(d.max_days_delayed)} color="var(--series-2)" label={String(d.max_days_delayed)} side="right" />
            </div>
          </li>
        ))}
      </ul>
      <div aria-hidden="true" className="mt-1 grid grid-cols-[minmax(0,9.5rem)_minmax(0,1fr)] gap-4 @md:grid-cols-[minmax(0,12rem)_minmax(0,1fr)]">
        <span />
        <div className="tabular relative h-4 text-[0.6875rem] text-muted-foreground">
          {ticks.map((t, i) => (
            <span
              key={t}
              className="absolute"
              style={{ left: pct(t), translate: i === 0 ? "0" : i === ticks.length - 1 ? "-100%" : "-50%" }}
            >
              {t}
              {i === ticks.length - 1 ? " days" : ""}
            </span>
          ))}
        </div>
      </div>
    </div>
  );
}

function Dot({ at, color, label, side }: { at: string; color: string; label: string; side: "left" | "right" }) {
  return (
    <span aria-hidden="true" className="absolute top-1/2 -translate-x-1/2 -translate-y-1/2" style={{ left: at }}>
      <span className="block size-3 rounded-full ring-2 ring-surface" style={{ background: color }} />
      <span
        className={`tabular absolute top-1/2 -translate-y-1/2 text-[0.6875rem] font-medium whitespace-nowrap text-foreground ${
          side === "left" ? "right-full mr-1.5" : "left-full ml-1.5"
        }`}
      >
        {label}
      </span>
    </span>
  );
}
