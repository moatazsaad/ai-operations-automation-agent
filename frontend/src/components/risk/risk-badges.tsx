// Small status badges shared by the risk review components. Colors follow
// lib/colors.ts; severity is also spelled out in text so it never relies on
// color alone.
import { Badge } from "@/components/ui/badge";
import type { ActionStatus, InventoryStatus, Severity } from "@/lib/types";

const SEVERITY_CLASS: Record<Severity, string> = {
  critical: "bg-destructive/15 text-destructive",
  high: "bg-[#eb6834]/15 text-[#b8441a] dark:text-[#f3916a]",
  medium: "bg-[#eda100]/15 text-[#8a5e00] dark:text-[#f5c04d]",
  low: "bg-muted text-muted-foreground",
};

export function SeverityBadge({ severity }: { severity: Severity }) {
  return <Badge className={SEVERITY_CLASS[severity]}>{severity.toUpperCase()}</Badge>;
}

// A stockout (zero on hand) is shown distinctly from low stock.
export function InventoryStatusBadge({ status }: { status: InventoryStatus | null }) {
  if (status === "stockout") {
    return <Badge variant="destructive">Stockout</Badge>;
  }
  if (status === "low_stock") {
    return <Badge variant="outline">Low stock</Badge>;
  }
  return null;
}

const ACTION_STATUS_CLASS: Record<ActionStatus, string> = {
  proposed: "bg-[#2a78d6]/15 text-[#1d5aa6] dark:text-[#7fb0ec]",
  approved: "bg-[#2a78d6]/15 text-[#1d5aa6] dark:text-[#7fb0ec]",
  executed: "bg-[#008300]/15 text-[#006400] dark:text-[#5fc35f]",
  failed: "bg-destructive/15 text-destructive",
  rejected: "bg-muted text-muted-foreground",
};

const ACTION_STATUS_LABEL: Record<ActionStatus, string> = {
  proposed: "Awaiting approval",
  approved: "Approved",
  executed: "Executed",
  failed: "Failed",
  rejected: "Rejected",
};

export function ActionStatusBadge({ status }: { status: ActionStatus }) {
  return <Badge className={ACTION_STATUS_CLASS[status]}>{ACTION_STATUS_LABEL[status]}</Badge>;
}
