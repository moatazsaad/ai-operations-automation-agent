// The deterministic risk register. Rendered in exactly the order the server
// returns it (app/services/risk_service.py prioritize()) - never re-sorted
// here, so the dashboard and the agent always agree on what comes first.
// Filtering by severity or text only hides rows; the rank shown is always
// the server's rank.
"use client";

import { useMemo, useState } from "react";
import { Search } from "lucide-react";
import { SeverityBadge, InventoryStatusBadge, SEVERITY_DOT } from "./risk-badges";
import { formatMoney } from "@/lib/format";
import type { Risk, Severity } from "@/lib/types";

const SEVERITIES: Severity[] = ["critical", "high", "medium", "low"];
const PAGE = 6;

const RAIL: Record<Severity, string> = {
  critical: "before:bg-sev-critical",
  high: "before:bg-sev-high",
  medium: "before:bg-sev-medium",
  low: "before:bg-sev-low/50",
};

export function RiskRegisterList({ risks }: { risks: Risk[] }) {
  const [severity, setSeverity] = useState<Severity | null>(null);
  const [query, setQuery] = useState("");
  const [limit, setLimit] = useState(PAGE);

  const counts = useMemo(() => {
    const c: Record<Severity, number> = { critical: 0, high: 0, medium: 0, low: 0 };
    risks.forEach((r) => (c[r.severity] += 1));
    return c;
  }, [risks]);

  const ranked = useMemo(() => risks.map((risk, index) => ({ risk, rank: index + 1 })), [risks]);
  const visible = useMemo(() => {
    const q = query.trim().toLowerCase();
    return ranked.filter(
      ({ risk }) =>
        (!severity || risk.severity === severity) &&
        (!q ||
          risk.title.toLowerCase().includes(q) ||
          risk.summary.toLowerCase().includes(q) ||
          risk.supplier_names.some((s) => s.toLowerCase().includes(q)))
    );
  }, [ranked, severity, query]);

  if (risks.length === 0) {
    return (
      <div className="rounded-xl border border-dashed border-hairline px-6 py-10 text-center">
        <p className="text-sm font-medium">No procurement risks detected.</p>
        <p className="mt-1 text-xs text-muted-foreground">The rules found nothing late, short or at risk.</p>
      </div>
    );
  }

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center gap-2">
        <div className="flex flex-wrap gap-1.5" role="group" aria-label="Filter by severity">
          <FilterChip active={severity === null} onClick={() => setSeverity(null)}>
            All <span className="figure text-muted-foreground">{risks.length}</span>
          </FilterChip>
          {SEVERITIES.filter((s) => counts[s] > 0).map((s) => (
            <FilterChip key={s} active={severity === s} onClick={() => setSeverity(severity === s ? null : s)}>
              <span aria-hidden="true" className={`size-1.5 rounded-full ${SEVERITY_DOT[s]}`} />
              <span className="capitalize">{s}</span> <span className="figure text-muted-foreground">{counts[s]}</span>
            </FilterChip>
          ))}
        </div>
        <label className="relative ml-auto w-full sm:w-64">
          <span className="sr-only">Search risks</span>
          <Search className="pointer-events-none absolute top-1/2 left-2.5 size-3.5 -translate-y-1/2 text-muted-foreground" />
          <input
            value={query}
            onChange={(e) => {
              setQuery(e.target.value);
              setLimit(PAGE);
            }}
            placeholder="Search item, supplier, PO..."
            className="h-8 w-full rounded-lg border border-input bg-surface pr-3 pl-8 text-sm outline-none placeholder:text-muted-foreground/70 focus:border-primary/50 focus:ring-3 focus:ring-primary/15"
          />
        </label>
      </div>

      {visible.length === 0 ? (
        <p className="rounded-xl border border-dashed border-hairline px-4 py-8 text-center text-sm text-muted-foreground">
          No risks match this filter.
        </p>
      ) : (
        <ol className="overflow-hidden rounded-xl border border-hairline bg-surface">
          {visible.slice(0, limit).map(({ risk, rank }) => (
            <li
              key={risk.risk_key}
              className={`relative border-b border-hairline px-4 py-3.5 pl-5 text-sm last:border-b-0 before:absolute before:inset-y-0 before:left-0 before:w-[3px] ${RAIL[risk.severity]}`}
            >
              <RiskHeadline risk={risk} rank={rank} />
              <p className="mt-1 pl-8 text-[0.8125rem] text-muted-foreground">{risk.summary}</p>
              <div className="pl-8">
                <RiskFacts risk={risk} />
                <DataQualityNote issues={risk.data_quality_issues} />
              </div>
            </li>
          ))}
        </ol>
      )}

      {visible.length > limit && (
        <div className="flex justify-center">
          <button
            type="button"
            onClick={() => setLimit(visible.length)}
            className="rounded-full border border-hairline bg-surface px-4 py-1.5 text-xs font-medium text-muted-foreground transition-colors hover:text-foreground"
          >
            Show all {visible.length} risks
          </button>
        </div>
      )}
    </div>
  );
}

function FilterChip({ active, onClick, children }: { active: boolean; onClick: () => void; children: React.ReactNode }) {
  return (
    <button
      type="button"
      onClick={onClick}
      aria-pressed={active}
      className={`inline-flex h-7 items-center gap-1.5 rounded-full border px-2.5 text-xs font-medium transition-colors ${
        active ? "border-foreground/20 bg-foreground/[0.06] text-foreground" : "border-hairline text-muted-foreground hover:text-foreground"
      }`}
    >
      {children}
    </button>
  );
}

export function RiskHeadline({ risk, rank }: { risk: Risk; rank: number }) {
  return (
    <div className="flex flex-wrap items-center gap-x-2 gap-y-1.5">
      <span className="figure w-6 text-xs text-muted-foreground">{String(rank).padStart(2, "0")}</span>
      <SeverityBadge severity={risk.severity} />
      <InventoryStatusBadge status={risk.inventory_status} />
      <span className="min-w-0 basis-full pl-8 font-medium sm:basis-auto sm:pl-0">{risk.title}</span>
    </div>
  );
}

// Values missing from the source data. Shown on the risk itself, because
// they change what the risk can claim (no quantity, no lateness).
export function DataQualityNote({ issues }: { issues: string[] }) {
  if (issues.length === 0) return null;
  return (
    <ul className="mt-1.5 space-y-0.5 text-xs text-[color-mix(in_oklch,var(--sev-medium),var(--foreground)_40%)]">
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
  if (facts.length === 0) return null;

  return (
    <ul className="mt-2 flex flex-wrap gap-1.5" title={risk.value_at_risk_basis}>
      {facts.map((fact) => (
        <li key={fact} className="figure rounded-md bg-muted px-1.5 py-0.5 text-[0.6875rem] text-muted-foreground">
          {fact}
        </li>
      ))}
    </ul>
  );
}
