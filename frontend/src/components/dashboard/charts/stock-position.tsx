// Stock position for every item below its reorder point: a bullet bar per
// item, each on its own scale (items are counted in different units).
// On hand is the solid bar, the reorder point a tick, safety stock a hatched
// band, and the suggested order an outline from on hand up to the level the
// order restores (reorder point + safety stock). Most-depleted first.
"use client";

import { useState } from "react";
import { Button } from "@/components/ui/button";
import type { ReorderRecommendation } from "@/lib/types";
import { ChartEmpty, LegendKey } from "./chart-kit";

const PAGE = 8;

export function StockPosition({ items }: { items: ReorderRecommendation[] }) {
  const [showAll, setShowAll] = useState(false);

  // Items with no safety stock can't have a suggested quantity; they're
  // listed in the data-quality notice instead of drawn with a guessed one.
  const drawable = items
    .filter((i) => i.safety_stock !== null && i.recommended_order_quantity !== null && i.reorder_point > 0)
    .sort((a, b) => a.current_stock / a.reorder_point - b.current_stock / b.reorder_point);
  const skipped = items.length - drawable.length;

  if (drawable.length === 0) return <ChartEmpty message="No items below their reorder point." height={200} />;

  const shown = showAll ? drawable : drawable.slice(0, PAGE);

  return (
    <div>
      <div className="mb-4 flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted-foreground">
        <LegendKey shape="bar" color="var(--foreground)">
          On hand
        </LegendKey>
        <LegendKey shape="tick" color="var(--sev-critical)">
          Reorder point
        </LegendKey>
        <LegendKey shape="hatch" color="var(--sev-medium)">
          Safety stock
        </LegendKey>
        <LegendKey shape="outline" color="var(--series-1)">
          Suggested order
        </LegendKey>
      </div>
      <ul className="space-y-2.5">
        {shown.map((item) => {
          const safety = item.safety_stock as number;
          const qty = item.recommended_order_quantity as number;
          const target = item.current_stock + qty;
          const scale = Math.max(target, item.reorder_point, 1) * 1.04;
          const pct = (v: number) => `${(Math.max(v, 0) / scale) * 100}%`;
          return (
            <li key={item.item_name} className="grid grid-cols-[minmax(0,9.5rem)_minmax(0,1fr)_4.5rem] items-center gap-4 @md:grid-cols-[minmax(0,12rem)_minmax(0,1fr)_5rem]">
              <div className="min-w-0">
                <p className="truncate text-[0.8125rem] font-medium" title={item.item_name}>
                  {item.item_name}
                </p>
                <p className="tabular text-[0.6875rem] text-muted-foreground">
                  {item.current_stock} of {item.reorder_point} · {item.category ?? "no category"}
                </p>
              </div>
              <div
                className="relative h-3.5"
                role="img"
                aria-label={`${item.item_name}: ${item.current_stock} on hand, reorder point ${item.reorder_point}, safety stock ${safety}, suggested order ${qty}`}
              >
                <span aria-hidden="true" className="absolute inset-0 rounded-[3px] bg-muted" />
                <span
                  aria-hidden="true"
                  className="absolute inset-y-0 left-0 rounded-l-[3px]"
                  style={{
                    width: pct(safety),
                    backgroundImage: "repeating-linear-gradient(135deg, color-mix(in oklch, var(--sev-medium) 70%, transparent) 0 1.5px, transparent 1.5px 4px)",
                  }}
                />
                <span
                  aria-hidden="true"
                  className="absolute inset-y-0 rounded-r-[3px] border border-dashed border-series-1"
                  style={{ left: pct(item.current_stock), width: pct(qty) }}
                />
                <span aria-hidden="true" className="absolute inset-y-[3px] left-0 rounded-r-[3px] bg-foreground" style={{ width: pct(item.current_stock) }} />
                <span aria-hidden="true" className="absolute -inset-y-1 w-[2px] rounded-full bg-sev-critical" style={{ left: `calc(${pct(item.reorder_point)} - 1px)` }} />
              </div>
              <p className="tabular text-right text-[0.8125rem]">
                <span className="font-medium">+{qty}</span>
                <span className="block text-[0.6875rem] text-muted-foreground">to order</span>
              </p>
            </li>
          );
        })}
      </ul>
      <div className="mt-4 flex flex-wrap items-center justify-between gap-2">
        <p className="text-xs text-muted-foreground">
          {skipped > 0 ? `${skipped} item${skipped === 1 ? "" : "s"} without safety stock not drawn. ` : ""}
          Suggested order = reorder point + safety stock - on hand.
        </p>
        {drawable.length > PAGE && (
          <Button variant="outline" size="sm" onClick={() => setShowAll((s) => !s)}>
            {showAll ? "Show fewer" : `Show all ${drawable.length}`}
          </Button>
        )}
      </div>
    </div>
  );
}
