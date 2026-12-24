// The rule-based briefing, KPIs and recommended actions. Nothing here
// queries anything - it only reshapes arrays that were already fetched, and
// none of it comes from a model (the UI labels it as rule-derived; the
// agent is what answers follow-up questions).
import type {
  LowStockItem,
  DelayedPurchaseOrder,
  SupplierPerformance,
  SupplierSpend,
  ReorderRecommendation,
  TopDelayedSupplier,
} from "./types";
import { formatMoney, pluralize } from "./format";

export function formatPercent(value: number): string {
  return `${value.toFixed(2)}%`;
}

export interface DashboardData {
  lowStockItems: LowStockItem[];
  delayedPurchaseOrders: DelayedPurchaseOrder[];
  supplierPerformance: SupplierPerformance[];
  spendBySupplier: SupplierSpend[];
  reorderRecommendations: ReorderRecommendation[];
  topDelayedSuppliers: TopDelayedSupplier[];
}

export function computeKpis(data: DashboardData) {
  const totalSpend = data.spendBySupplier.reduce((sum, s) => sum + s.total_spend, 0);

  // Unweighted mean of per-supplier rates (appendix B) - the UI says so.
  const avgOnTime = data.supplierPerformance.length
    ? data.supplierPerformance.reduce((sum, s) => sum + s.on_time_delivery_rate, 0) /
      data.supplierPerformance.length
    : 0;

  return {
    lowStockCount: data.lowStockItems.length,
    delayedPoCount: data.delayedPurchaseOrders.length,
    reorderCount: data.reorderRecommendations.length,
    // Raw numbers, not pre-formatted strings - the KPI panel animates these
    // with AnimatedCounter, which needs the real number to count up from 0.
    totalSpend,
    avgOnTime,
  };
}

// One briefing line, and the question that hands it to the agent.
export interface BriefingItem {
  text: string;
  prompt: string;
  tone: "risk" | "info";
}

// Each SQL query behind these arrays already sorts server-side (e.g. spend
// by supplier is ORDER BY total_spend DESC), so index [0] is already "the
// top one" - no re-sorting needed here.
export function buildInsights(data: DashboardData): BriefingItem[] {
  const insights: BriefingItem[] = [];

  if (data.delayedPurchaseOrders.length) {
    insights.push({
      text: `${pluralize(data.delayedPurchaseOrders.length, "purchase order")} ${data.delayedPurchaseOrders.length === 1 ? "is" : "are"} delayed and may need supplier follow-up.`,
      prompt: "Show me delayed purchase orders",
      tone: "risk",
    });
  }

  if (data.lowStockItems.length) {
    insights.push({
      text: `${pluralize(data.lowStockItems.length, "item")} ${data.lowStockItems.length === 1 ? "is" : "are"} below the reorder point and may create inventory risk.`,
      prompt: "Show me low stock items",
      tone: "risk",
    });
  }

  if (data.spendBySupplier.length) {
    const topSupplier = data.spendBySupplier[0];
    insights.push({
      text: `${topSupplier.supplier_name} has the highest procurement spend at ${formatMoney(topSupplier.total_spend)}.`,
      prompt: `How does ${topSupplier.supplier_name} perform on delivery compared with other suppliers?`,
      tone: "info",
    });
  }

  if (data.topDelayedSuppliers.length) {
    const worst = data.topDelayedSuppliers[0];
    insights.push({
      text:
        `${worst.supplier_name} is the most delayed supplier: ${pluralize(worst.delayed_po_count, "delayed PO")}, ` +
        `${worst.average_days_delayed} days late on average and ${worst.max_days_delayed} at most.`,
      prompt: "Show me top delayed suppliers by average days delayed",
      tone: "risk",
    });
  }

  if (data.supplierPerformance.length) {
    const riskySupplier = data.supplierPerformance[0];
    insights.push({
      text: `${riskySupplier.supplier_name} should be reviewed due to supplier performance risk.`,
      prompt: `Summarise supplier performance for ${riskySupplier.supplier_name}`,
      tone: "info",
    });
  }

  if (insights.length === 0) {
    insights.push({
      text: "No major procurement risks detected at this time.",
      prompt: "Give me an overview of current procurement risks",
      tone: "info",
    });
  }

  return insights;
}

export type ActionKind = "reorder" | "safety_stock" | "follow_up" | "supplier_review";

export interface ActionGroup {
  kind: ActionKind;
  items: string[];
}

// The same action lines as before, grouped by kind so a long list reads as
// four decisions rather than a wall of sentences. Order inside each group is
// the server's order.
export function buildActions(data: DashboardData): ActionGroup[] {
  const reorder: string[] = [];
  const safetyStock: string[] = [];
  for (const item of data.reorderRecommendations) {
    if (item.recommended_order_quantity === null) {
      safetyStock.push(
        `Record a safety stock for ${item.item_name} - its reorder quantity can't be computed without one.`
      );
    } else {
      reorder.push(`Reorder ${item.recommended_order_quantity} units of ${item.item_name}.`);
    }
  }

  const followUp = data.delayedPurchaseOrders.map(
    (order) => `Follow up with ${order.supplier_name} for delayed PO #${order.purchase_order_id}.`
  );

  const review: string[] = [];
  if (data.topDelayedSuppliers.length) {
    const worst = data.topDelayedSuppliers[0];
    review.push(
      `Prioritize supplier review for ${worst.supplier_name} because it has ${worst.delayed_po_count} delayed POs.`
    );
  }
  if (data.supplierPerformance.length) {
    review.push("Review supplier scorecard and prioritize suppliers with delays or low on-time rate.");
  }

  const groups: ActionGroup[] = [
    { kind: "reorder", items: reorder },
    { kind: "safety_stock", items: safetyStock },
    { kind: "follow_up", items: followUp },
    { kind: "supplier_review", items: review },
  ];
  return groups.filter((g) => g.items.length > 0);
}
