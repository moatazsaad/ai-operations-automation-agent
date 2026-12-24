import { ChartScatter, FileText, Inbox, Table2, TriangleAlert } from "lucide-react";
import type { LucideIcon } from "lucide-react";
import type { ViewId } from "@/hooks/use-view";

export const NAV_ITEMS: { id: ViewId; label: string; icon: LucideIcon }[] = [
  { id: "today", label: "Today", icon: Inbox },
  { id: "risks", label: "Risks", icon: TriangleAlert },
  { id: "analytics", label: "Analytics", icon: ChartScatter },
  { id: "data", label: "Data", icon: Table2 },
  { id: "reports", label: "Reports", icon: FileText },
];
