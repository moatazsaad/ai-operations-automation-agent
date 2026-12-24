// Small status marks shared by the risk components. Colours come from the
// severity tokens in globals.css; every mark also spells its state out in
// text, so nothing relies on colour alone.
import { Check, CircleDashed, X } from "lucide-react";
import type { ActionStatus, EvidenceLevel, InventoryStatus, Severity } from "@/lib/types";
import { cn } from "@/lib/utils";

const BASE =
  "inline-flex h-5 shrink-0 items-center gap-1.5 rounded-[5px] px-1.5 text-[0.6875rem] leading-none font-medium whitespace-nowrap";

const SEVERITY_CLASS: Record<Severity, string> = {
  critical: "bg-sev-critical/12 text-sev-critical-ink",
  high: "bg-sev-high/14 text-sev-high-ink",
  medium: "bg-sev-medium/20 text-sev-medium-ink",
  low: "bg-muted text-muted-foreground",
};

export const SEVERITY_DOT: Record<Severity, string> = {
  critical: "bg-sev-critical",
  high: "bg-sev-high",
  medium: "bg-sev-medium",
  low: "bg-sev-low",
};

export const SEVERITY_RAIL: Record<Severity, string> = {
  critical: "before:bg-sev-critical",
  high: "before:bg-sev-high",
  medium: "before:bg-sev-medium",
  low: "before:bg-sev-low/60",
};

const SEVERITY_LABEL: Record<Severity, string> = {
  critical: "Critical",
  high: "High",
  medium: "Medium",
  low: "Low",
};

export function SeverityBadge({ severity, className }: { severity: Severity; className?: string }) {
  return (
    <span className={cn(BASE, SEVERITY_CLASS[severity], className)}>
      <span aria-hidden="true" className={cn("size-1.5 rounded-full", SEVERITY_DOT[severity])} />
      {SEVERITY_LABEL[severity]}
    </span>
  );
}

// What the rule detected, in a reader's words (app/services/risk_service.py).
export const RISK_TYPE_LABEL: Record<string, string> = {
  po_critically_overdue: "Overdue purchase order",
  inventory_delayed_inbound: "Low stock, inbound late",
  inventory_no_inbound: "Low stock, nothing inbound",
  supplier_unreliable: "Unreliable supplier",
};

export function riskTypeLabel(type: string): string {
  return RISK_TYPE_LABEL[type] ?? type.replace(/_/g, " ").replace(/^\w/, (c) => c.toUpperCase());
}

// A stockout (zero on hand) is shown distinctly from low stock.
export function InventoryStatusBadge({ status }: { status: InventoryStatus | null }) {
  if (status === "stockout") {
    return <span className={cn(BASE, "bg-sev-critical text-white")}>Stockout</span>;
  }
  // "Low stock" is already in every such risk's type and title; only the
  // stockout - the case that has already gone wrong - earns a badge.
  return null;
}

const ACTION_STATUS: Record<ActionStatus, { label: string; className: string }> = {
  proposed: { label: "Awaiting approval", className: "bg-agent/12 text-agent-ink" },
  approved: { label: "Approved", className: "bg-agent/12 text-agent-ink" },
  executed: { label: "Executed", className: "bg-positive/14 text-positive-ink" },
  failed: { label: "Failed", className: "bg-sev-critical/12 text-sev-critical-ink" },
  rejected: { label: "Rejected", className: "bg-muted text-muted-foreground" },
};

export function ActionStatusBadge({ status }: { status: ActionStatus }) {
  const { label, className } = ACTION_STATUS[status];
  return (
    <span className={cn(BASE, className)}>
      {status === "proposed" && <CircleDashed aria-hidden="true" className="size-3" />}
      {status === "executed" && <Check aria-hidden="true" className="size-3" />}
      {(status === "rejected" || status === "failed") && <X aria-hidden="true" className="size-3" />}
      {label}
    </span>
  );
}

// The code-computed evidence check (app/services/evidence_service.py). Not
// a probability: it says what the system could and couldn't check.
const EVIDENCE: Record<EvidenceLevel, { label: string; className: string }> = {
  conflicting: { label: "Conflicts with data", className: "bg-sev-critical/12 text-sev-critical-ink" },
  limited: { label: "Partly checked", className: "bg-sev-medium/20 text-sev-medium-ink" },
  checked: { label: "Figures checked", className: "bg-positive/14 text-positive-ink" },
};

export function EvidenceBadge({ level }: { level: EvidenceLevel }) {
  const { label, className } = EVIDENCE[level];
  return <span className={cn(BASE, className)}>{label}</span>;
}
