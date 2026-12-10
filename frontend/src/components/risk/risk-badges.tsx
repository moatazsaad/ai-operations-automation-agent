// Small status badges shared by the risk review components. Colors come
// from the severity tokens in globals.css; every badge also spells its state
// out in text, so nothing relies on color alone.
import type { ActionStatus, EvidenceLevel, InventoryStatus, Severity } from "@/lib/types";

const BASE = "inline-flex h-5 shrink-0 items-center gap-1 rounded-md px-1.5 text-[0.6875rem] font-medium whitespace-nowrap";

const SEVERITY_CLASS: Record<Severity, string> = {
  critical: "bg-sev-critical/12 text-sev-critical",
  high: "bg-sev-high/14 text-[color-mix(in_oklch,var(--sev-high),var(--foreground)_25%)]",
  medium: "bg-sev-medium/16 text-[color-mix(in_oklch,var(--sev-medium),var(--foreground)_40%)]",
  low: "bg-muted text-muted-foreground",
};

export const SEVERITY_DOT: Record<Severity, string> = {
  critical: "bg-sev-critical",
  high: "bg-sev-high",
  medium: "bg-sev-medium",
  low: "bg-sev-low",
};

export function SeverityBadge({ severity }: { severity: Severity }) {
  return (
    <span className={`${BASE} uppercase tracking-wide ${SEVERITY_CLASS[severity]}`}>
      <span aria-hidden="true" className={`size-1.5 rounded-full ${SEVERITY_DOT[severity]}`} />
      {severity}
    </span>
  );
}

// A stockout (zero on hand) is shown distinctly from low stock.
export function InventoryStatusBadge({ status }: { status: InventoryStatus | null }) {
  if (status === "stockout") {
    return <span className={`${BASE} bg-sev-critical text-white`}>Stockout</span>;
  }
  if (status === "low_stock") {
    return <span className={`${BASE} border border-hairline text-muted-foreground`}>Low stock</span>;
  }
  return null;
}

const ACTION_STATUS_CLASS: Record<ActionStatus, string> = {
  proposed: "bg-primary/12 text-primary",
  approved: "bg-primary/12 text-primary",
  executed: "bg-positive/14 text-positive",
  failed: "bg-sev-critical/12 text-sev-critical",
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
  return (
    <span className={`${BASE} ${ACTION_STATUS_CLASS[status]}`}>
      {status === "proposed" && <span aria-hidden="true" className="size-1.5 animate-pulse rounded-full bg-primary" />}
      {ACTION_STATUS_LABEL[status]}
    </span>
  );
}

// The code-computed evidence check (app/services/evidence_service.py). Not
// a probability: it says what the system could and couldn't check.
const EVIDENCE_CLASS: Record<EvidenceLevel, string> = {
  conflicting: "bg-sev-critical/12 text-sev-critical",
  limited: "bg-sev-medium/16 text-[color-mix(in_oklch,var(--sev-medium),var(--foreground)_40%)]",
  checked: "bg-positive/14 text-positive",
};

const EVIDENCE_LABEL: Record<EvidenceLevel, string> = {
  conflicting: "Conflicts with data",
  limited: "Partly checked",
  checked: "Figures checked",
};

export function EvidenceBadge({ level }: { level: EvidenceLevel }) {
  return <span className={`${BASE} ${EVIDENCE_CLASS[level]}`}>{EVIDENCE_LABEL[level]}</span>;
}
