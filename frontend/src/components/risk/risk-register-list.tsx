// The deterministic risk register. Rendered in exactly the order the server
// returns it (app/services/risk_service.py prioritize()) - never re-sorted
// here, so the dashboard and the agent always agree on what comes first.
"use client";

import { SeverityBadge, InventoryStatusBadge } from "./risk-badges";
import { formatMoney } from "@/lib/format";
import type { Risk } from "@/lib/types";

export function RiskRegisterList({ risks }: { risks: Risk[] }) {
  if (risks.length === 0) {
    return (
      <p className="rounded-lg border bg-card px-4 py-3 text-sm text-muted-foreground">
        No procurement risks detected.
      </p>
    );
  }

  return (
    <ol className="space-y-2">
      {risks.map((risk, index) => (
        <li key={risk.risk_key} className="rounded-lg border bg-card px-4 py-3 text-sm">
          <RiskHeadline risk={risk} rank={index + 1} />
          <p className="mt-1 text-muted-foreground">{risk.summary}</p>
          <RiskFacts risk={risk} />
          <DataQualityNote issues={risk.data_quality_issues} />
        </li>
      ))}
    </ol>
  );
}

export function RiskHeadline({ risk, rank }: { risk: Risk; rank: number }) {
  return (
    <div className="flex flex-wrap items-center gap-2">
      <span className="w-5 text-right font-mono text-xs text-muted-foreground">{rank}</span>
      <SeverityBadge severity={risk.severity} />
      <InventoryStatusBadge status={risk.inventory_status} />
      <span className="font-medium">{risk.title}</span>
    </div>
  );
}

// Values missing from the source data. Shown on the risk itself, because
// they change what the risk can claim (no quantity, no lateness).
export function DataQualityNote({ issues }: { issues: string[] }) {
  if (issues.length === 0) return null;
  return (
    <ul className="mt-1 space-y-0.5 text-xs text-amber-700 dark:text-amber-400">
      {issues.map((issue) => (
        <li key={issue}>Data gap: {issue}</li>
      ))}
    </ul>
  );
}

function RiskFacts({ risk }: { risk: Risk }) {
  const facts: string[] = [];
  if (risk.value_at_risk > 0) facts.push(`Exposure ${formatMoney(risk.value_at_risk)}`);
  if (risk.urgency_days > 0) facts.push(`${risk.urgency_days} days late`);
  if (risk.purchase_order_ids.length > 0) {
    facts.push(`PO ${risk.purchase_order_ids.map((id) => `#${id}`).join(", ")}`);
  }
  if (risk.inventory_status) {
    facts.push(
      risk.qualified_suppliers.length > 0
        ? `Qualified supplier: ${risk.qualified_suppliers.join(", ")}`
        : "No qualified supplier on record"
    );
  }

  return (
    <p className="mt-1 text-xs text-muted-foreground" title={risk.value_at_risk_basis}>
      {facts.join(" · ")}
    </p>
  );
}
