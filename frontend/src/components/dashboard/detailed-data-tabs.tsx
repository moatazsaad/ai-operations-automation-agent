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
    { value: "reorder", label: "Reorder recommendations", rows: props.reorderRecommendations, empty: "No reorder recommendations." },
    { value: "low-stock", label: "Low stock", rows: props.lowStockItems, empty: "No low-stock items." },
    { value: "delayed-pos", label: "Delayed POs", rows: props.delayedPurchaseOrders, empty: "No delayed purchase orders." },
    {
      value: "supplier-performance",
      label: "Supplier performance",
      rows: props.supplierPerformance,
      empty: "No supplier performance data.",
    },
    { value: "spend", label: "Spend by supplier", rows: props.spendBySupplier, empty: "No spend data." },
    {
      value: "top-delayed",
      label: "Top delayed suppliers",
      rows: props.topDelayedSuppliers,
      empty: "No delayed supplier severity data.",
    },
  ] as const;

  return (
    <Tabs defaultValue="reorder">
      <div className="scrollbar-none -mx-4 overflow-x-auto px-4 sm:mx-0 sm:px-0">
        <TabsList variant="segment">
          {tabs.map((tab) => (
            <TabsTrigger key={tab.value} value={tab.value}>
              {tab.label}
              <span className="tabular text-[0.6875rem] text-muted-foreground">{tab.rows.length}</span>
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
