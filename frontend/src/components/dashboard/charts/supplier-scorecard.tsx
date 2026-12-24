// Every supplier on one sortable table: spend (with its bar and share),
// delivered on-time rate (on a 0-100 meter), and delayed against total POs.
// It replaces three top-10 bar charts that each showed one of these columns
// on its own - here they can be read across a row.
"use client";

import { useMemo, useState } from "react";
import { ArrowDown, ArrowUp } from "lucide-react";
import { formatMoney, formatMoneyCompact } from "@/lib/format";
import type { SupplierPerformance } from "@/lib/types";
import { cn } from "@/lib/utils";

type SortKey = "supplier_name" | "total_spend" | "on_time_delivery_rate" | "delayed_purchase_orders";

const COLUMNS: { key: SortKey; label: string; numeric: boolean; className?: string }[] = [
  { key: "supplier_name", label: "Supplier", numeric: false },
  { key: "total_spend", label: "Spend", numeric: true, className: "w-[34%]" },
  { key: "on_time_delivery_rate", label: "On-time", numeric: true, className: "w-[24%]" },
  { key: "delayed_purchase_orders", label: "Delayed POs", numeric: true, className: "w-[16%]" },
];

export function SupplierScorecard({ suppliers, watch }: { suppliers: SupplierPerformance[]; watch: Set<string> }) {
  const [sort, setSort] = useState<{ key: SortKey; dir: "asc" | "desc" }>({ key: "total_spend", dir: "desc" });

  const total = suppliers.reduce((s, x) => s + x.total_spend, 0);
  const maxSpend = Math.max(...suppliers.map((s) => s.total_spend), 1);

  const rows = useMemo(() => {
    const sorted = [...suppliers].sort((a, b) => {
      const av = a[sort.key];
      const bv = b[sort.key];
      const cmp = typeof av === "number" && typeof bv === "number" ? av - bv : String(av).localeCompare(String(bv));
      return sort.dir === "asc" ? cmp : -cmp;
    });
    return sorted;
  }, [suppliers, sort]);

  function toggle(key: SortKey, numeric: boolean) {
    setSort((s) =>
      s.key === key ? { key, dir: s.dir === "asc" ? "desc" : "asc" } : { key, dir: numeric ? "desc" : "asc" }
    );
  }

  if (suppliers.length === 0) {
    return <p className="px-5 py-8 text-center text-sm text-muted-foreground">No supplier performance data.</p>;
  }

  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[640px] text-sm">
        <caption className="sr-only">Supplier scorecard, sortable by column</caption>
        <thead>
          <tr className="border-y border-hairline bg-sunken/70">
            {COLUMNS.map((col) => {
              const active = sort.key === col.key;
              const Icon = sort.dir === "asc" ? ArrowUp : ArrowDown;
              return (
                <th
                  key={col.key}
                  scope="col"
                  aria-sort={active ? (sort.dir === "asc" ? "ascending" : "descending") : "none"}
                  className={cn("p-0 text-left font-medium", col.className)}
                >
                  <button
                    type="button"
                    onClick={() => toggle(col.key, col.numeric)}
                    className={cn(
                      "flex w-full items-center gap-1 px-4 py-2 text-xs transition-colors hover:text-foreground focus-visible:-outline-offset-2",
                      active ? "text-foreground" : "text-muted-foreground",
                      col.key === "delayed_purchase_orders" && "justify-end"
                    )}
                  >
                    {col.label}
                    <Icon aria-hidden="true" className={cn("size-3", active ? "opacity-100" : "opacity-0")} />
                  </button>
                </th>
              );
            })}
          </tr>
        </thead>
        <tbody className="divide-y divide-hairline">
          {rows.map((s) => {
            const rated = s.delivered_purchase_orders > 0;
            const share = total > 0 ? (s.total_spend / total) * 100 : 0;
            const onWatch = watch.has(s.supplier_name);
            return (
              <tr key={s.supplier_name} className="transition-colors hover:bg-sunken/60">
                <th scope="row" className="px-4 py-2.5 text-left font-normal">
                  <span className="flex items-center gap-2">
                    <span className="truncate font-medium">{s.supplier_name}</span>
                    {onWatch && (
                      <span className="inline-flex shrink-0 items-center gap-1 rounded-[5px] bg-sev-critical/10 px-1.5 py-px text-[0.6875rem] font-medium text-sev-critical-ink">
                        <span aria-hidden="true" className="size-1.5 rounded-full bg-sev-critical" />
                        Watch
                      </span>
                    )}
                  </span>
                </th>
                <td className="px-4 py-2.5" title={formatMoney(s.total_spend)}>
                  <div className="flex items-center gap-3">
                    <span className="tabular w-14 shrink-0 text-right">{formatMoneyCompact(s.total_spend)}</span>
                    <span className="relative h-2 flex-1 overflow-hidden rounded-r-[3px]" aria-hidden="true">
                      <span className="absolute inset-y-0 left-0 rounded-r-[3px] bg-series-1" style={{ width: `${(s.total_spend / maxSpend) * 100}%` }} />
                    </span>
                    <span className="tabular w-11 shrink-0 text-right text-xs text-muted-foreground">{share.toFixed(1)}%</span>
                  </div>
                </td>
                <td className="px-4 py-2.5">
                  {rated ? (
                    <div className="flex items-center gap-3">
                      <span className="tabular w-11 shrink-0 text-right">{s.on_time_delivery_rate.toFixed(0)}%</span>
                      <span className="relative h-2 flex-1 rounded-full bg-muted" aria-hidden="true">
                        <span
                          className="absolute inset-y-0 left-0 rounded-full bg-foreground/70"
                          style={{ width: `${Math.min(Math.max(s.on_time_delivery_rate, 0), 100)}%` }}
                        />
                      </span>
                    </div>
                  ) : (
                    <span className="text-xs text-muted-foreground italic">nothing delivered yet</span>
                  )}
                </td>
                <td className="tabular px-4 py-2.5 text-right">
                  <span className={cn(s.delayed_purchase_orders > 0 && "font-medium")}>{s.delayed_purchase_orders}</span>
                  <span className="text-muted-foreground"> / {s.total_purchase_orders}</span>
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
