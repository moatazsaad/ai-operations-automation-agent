// The six detailed data tables, one tab each, every one searchable,
// sortable and exportable.
"use client";

import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { DataTable } from "./data-table";
import type {
  LowStockItem,
  DelayedPurchaseOrder,
  SupplierPerformance,
  SupplierSpend,
  ReorderRecommendation,
  TopDelayedSupplier,
} from "@/lib/types";

interface DetailedDataTabsProps {
  reorderRecommendations: ReorderRecommendation[];
  lowStockItems: LowStockItem[];
  delayedPurchaseOrders: DelayedPurchaseOrder[];
  supplierPerformance: SupplierPerformance[];
  spendBySupplier: SupplierSpend[];
  topDelayedSuppliers: TopDelayedSupplier[];
}

export function DetailedDataTabs(props: DetailedDataTabsProps) {
  const tabs = [
    { value: "reorder", label: "Reorder Recommendations", rows: props.reorderRecommendations, empty: "No reorder recommendations." },
    { value: "low-stock", label: "Low Stock", rows: props.lowStockItems, empty: "No low-stock items." },
    { value: "delayed-pos", label: "Delayed POs", rows: props.delayedPurchaseOrders, empty: "No delayed purchase orders." },
    {
      value: "supplier-performance",
      label: "Supplier Performance",
      rows: props.supplierPerformance,
      empty: "No supplier performance data.",
    },
    { value: "spend", label: "Spend by Supplier", rows: props.spendBySupplier, empty: "No spend data." },
    {
      value: "top-delayed",
      label: "Top Delayed Suppliers",
      rows: props.topDelayedSuppliers,
      empty: "No delayed supplier severity data.",
    },
  ] as const;

  return (
    <Tabs defaultValue="reorder">
      <div className="scrollbar-none -mx-4 overflow-x-auto px-4 sm:mx-0 sm:px-0">
        <TabsList className="h-auto w-max">
          {tabs.map((tab) => (
            <TabsTrigger key={tab.value} value={tab.value} className="gap-2 px-3 py-1">
              {tab.label}
              <span className="figure rounded bg-foreground/[0.06] px-1 text-[0.6875rem] text-muted-foreground">
                {tab.rows.length}
              </span>
            </TabsTrigger>
          ))}
        </TabsList>
      </div>

      {tabs.map((tab) => (
        <TabsContent key={tab.value} value={tab.value} className="mt-4">
          <DataTable rows={tab.rows as object[]} emptyMessage={tab.empty} exportName={tab.value} />
        </TabsContent>
      ))}
    </Tabs>
  );
}
