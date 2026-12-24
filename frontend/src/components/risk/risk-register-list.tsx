// The deterministic risk register. Rendered in exactly the order the server
// returns it (app/services/risk_service.py prioritize()) - never re-sorted
// here, so the dashboard and the agent always agree on what comes first.
// Filtering by severity, type or text only hides rows; the rank shown is
// always the server's rank.
"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { AnimatePresence, motion } from "motion/react";
import { ChevronDown, SearchX } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Chip, Count, EmptyState, SearchField } from "@/components/ui/kit";
import { AgentMark } from "@/components/agent/agent-mark";
import { useAgent } from "@/components/agent/agent-context";
import { InventoryStatusBadge, SEVERITY_DOT, SEVERITY_RAIL, SeverityBadge, riskTypeLabel } from "./risk-badges";
import { formatMoney, formatMoneyCompact } from "@/lib/format";
import type { Risk, Severity } from "@/lib/types";
import { cn } from "@/lib/utils";

const SEVERITIES: Severity[] = ["critical", "high", "medium", "low"];
const PAGE = 15;

export function RiskRegisterList({ risks, focusKey }: { risks: Risk[]; focusKey?: string | null }) {
  const [severity, setSeverity] = useState<Severity | null>(null);
  const [type, setType] = useState<string>("");
  const [query, setQuery] = useState("");
  // Arriving with a risk in hand: render enough rows to include it.
  const [limit, setLimit] = useState(() => {
    const index = focusKey ? risks.findIndex((r) => r.risk_key === focusKey) : -1;
    return index >= PAGE ? index + 1 : PAGE;
  });
  const [expanded, setExpanded] = useState<Set<string>>(() => new Set(focusKey ? [focusKey] : []));
  const listRef = useRef<HTMLOListElement>(null);

  const counts = useMemo(() => {
    const c: Record<Severity, number> = { critical: 0, high: 0, medium: 0, low: 0 };
    risks.forEach((r) => (c[r.severity] += 1));
    return c;
  }, [risks]);

  const types = useMemo(() => Array.from(new Set(risks.map((r) => r.risk_type))), [risks]);
  const ranked = useMemo(() => risks.map((risk, index) => ({ risk, rank: index + 1 })), [risks]);

  const visible = useMemo(() => {
    const q = query.trim().toLowerCase();
    // "PO 281", "#281" and "281" all find purchase order 281.
    const poId = q.replace(/^po\s*/, "").replace(/^#/, "");
    return ranked.filter(
      ({ risk }) =>
        (!severity || risk.severity === severity) &&
        (!type || risk.risk_type === type) &&
        (!q ||
          risk.title.toLowerCase().includes(q) ||
          risk.summary.toLowerCase().includes(q) ||
          risk.supplier_names.some((s) => s.toLowerCase().includes(q)) ||
          risk.purchase_order_ids.some((id) => String(id) === poId))
    );
  }, [ranked, severity, type, query]);

  // ...and scroll it into view, open, with focus on it.
  useEffect(() => {
    if (!focusKey) return;
    requestAnimationFrame(() => {
      const row = listRef.current?.querySelector<HTMLElement>(`[data-risk-key="${CSS.escape(focusKey)}"]`);
      row?.scrollIntoView({ block: "center", behavior: "smooth" });
      row?.querySelector<HTMLElement>("button")?.focus({ preventScroll: true });
    });
  }, [focusKey, risks]);

  function toggle(key: string) {
    setExpanded((current) => {
      const next = new Set(current);
      if (next.has(key)) next.delete(key);
      else next.add(key);
      return next;
    });
  }

  if (risks.length === 0) {
    return (
      <div className="panel">
        <EmptyState title="No procurement risks detected">The rules found nothing late, short or at risk.</EmptyState>
      </div>
    );
  }

  const filtered = severity !== null || type !== "" || query.trim() !== "";

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center gap-2">
        <div className="flex flex-wrap gap-1.5" role="group" aria-label="Filter by severity">
          <Chip active={severity === null} onClick={() => setSeverity(null)}>
            All <Count>{risks.length}</Count>
          </Chip>
          {SEVERITIES.filter((s) => counts[s] > 0).map((s) => (
            <Chip key={s} active={severity === s} onClick={() => setSeverity(severity === s ? null : s)}>
              <span aria-hidden="true" className={cn("size-1.5 rounded-full", SEVERITY_DOT[s])} />
              <span className="capitalize">{s}</span> <Count>{counts[s]}</Count>
            </Chip>
          ))}
        </div>
        <div className="ml-auto flex w-full flex-wrap gap-2 @2xl:w-auto">
          <label className="relative min-w-0 flex-1 @2xl:w-52 @2xl:flex-none">
            <span className="sr-only">Filter by risk type</span>
            <select
              value={type}
              onChange={(e) => setType(e.target.value)}
              className="h-8 w-full appearance-none rounded-md border border-input bg-surface pr-8 pl-2.5 text-[0.8125rem] outline-none focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/20"
            >
              <option value="">All risk types</option>
              {types.map((t) => (
                <option key={t} value={t}>
                  {riskTypeLabel(t)}
                </option>
              ))}
            </select>
            <ChevronDown aria-hidden="true" className="pointer-events-none absolute top-1/2 right-2.5 size-3.5 -translate-y-1/2 text-muted-foreground" />
          </label>
          <SearchField
            value={query}
            onChange={(value) => {
              setQuery(value);
              setLimit(PAGE);
            }}
            label="Search risks"
            placeholder="Item, supplier or PO"
            className="min-w-0 flex-1 @2xl:w-56 @2xl:flex-none"
          />
        </div>
      </div>

      <p className="sr-only" aria-live="polite">
        {filtered ? `${visible.length} of ${risks.length} risks shown` : ""}
      </p>

      {visible.length === 0 ? (
        <div className="panel">
          <EmptyState
            icon={SearchX}
            title="No risks match these filters"
            action={
              <Button
                variant="outline"
                size="sm"
                onClick={() => {
                  setSeverity(null);
                  setType("");
                  setQuery("");
                }}
              >
                Clear filters
              </Button>
            }
          />
        </div>
      ) : (
        <ol ref={listRef} className="panel divide-y divide-hairline overflow-hidden">
          {visible.slice(0, limit).map(({ risk, rank }) => (
            <RiskRow
              key={risk.risk_key}
              risk={risk}
              rank={rank}
              open={expanded.has(risk.risk_key)}
              onToggle={() => toggle(risk.risk_key)}
            />
          ))}
        </ol>
      )}

      {visible.length > limit && (
        <div className="flex items-center justify-center gap-3 pt-1">
          <p className="tabular text-xs text-muted-foreground">
            Showing {limit} of {visible.length}
          </p>
          <Button variant="outline" size="sm" onClick={() => setLimit(visible.length)}>
            Show all
          </Button>
        </div>
      )}
    </div>
  );
}

function RiskRow({ risk, rank, open, onToggle }: { risk: Risk; rank: number; open: boolean; onToggle: () => void }) {
  const panelId = `risk-${rank}`;
  return (
    <li
      data-risk-key={risk.risk_key}
      className={cn(
        "relative before:absolute before:inset-y-0 before:left-0 before:w-[3px]",
        SEVERITY_RAIL[risk.severity],
        open && "bg-sunken/60"
      )}
    >
      <button
        type="button"
        onClick={onToggle}
        aria-expanded={open}
        aria-controls={panelId}
        className="group grid w-full grid-cols-[2rem_minmax(0,1fr)_auto] items-start gap-x-3 py-3.5 pr-4 pl-4 text-left transition-colors hover:bg-sunken focus-visible:-outline-offset-2 @2xl:grid-cols-[2rem_minmax(0,1fr)_6rem_5.5rem_1rem]"
      >
        <span className="figure pt-0.5 text-xs text-muted-foreground">{String(rank).padStart(2, "0")}</span>
        <span className="min-w-0">
          <span className="flex flex-wrap items-center gap-1.5">
            <SeverityBadge severity={risk.severity} />
            <InventoryStatusBadge status={risk.inventory_status} />
            <span className="text-xs text-muted-foreground">{riskTypeLabel(risk.risk_type)}</span>
          </span>
          <span className="mt-1.5 block text-sm leading-snug font-medium text-pretty">{risk.title}</span>
          <RiskMeta risk={risk} className="mt-1 @2xl:hidden" />
        </span>
        <span className="tabular hidden pt-0.5 text-right text-sm @2xl:block">
          {risk.value_at_risk > 0 ? (
            <>
              {formatMoneyCompact(risk.value_at_risk)}
              <span className="block text-[0.6875rem] text-muted-foreground">exposure</span>
            </>
          ) : (
            <span className="text-muted-foreground">-</span>
          )}
        </span>
        <span className="tabular hidden pt-0.5 text-right text-sm @2xl:block">
          {risk.urgency_days > 0 ? (
            <>
              {risk.urgency_days} d
              <span className="block text-[0.6875rem] text-muted-foreground">late</span>
            </>
          ) : (
            <span className="text-muted-foreground">-</span>
          )}
        </span>
        <ChevronDown
          aria-hidden="true"
          className={cn("mt-1 size-4 text-muted-foreground transition-transform duration-200", open && "rotate-180")}
        />
      </button>

      <AnimatePresence initial={false}>
        {open && (
          <motion.div
            id={panelId}
            initial={{ height: 0, opacity: 0 }}
            animate={{ height: "auto", opacity: 1 }}
            exit={{ height: 0, opacity: 0 }}
            transition={{ duration: 0.22, ease: [0.22, 1, 0.36, 1] }}
            className="overflow-hidden"
          >
            <RiskDetail risk={risk} />
          </motion.div>
        )}
      </AnimatePresence>
    </li>
  );
}

/** One line of the facts that identify a risk: exposure, lateness, POs. */
export function RiskMeta({ risk, className }: { risk: Risk; className?: string }) {
  const parts: string[] = [];
  if (risk.value_at_risk > 0) parts.push(`${formatMoneyCompact(risk.value_at_risk)} exposure`);
  if (risk.urgency_days > 0) parts.push(`${risk.urgency_days} days late`);
  if (risk.purchase_order_ids.length > 0) {
    const ids = risk.purchase_order_ids;
    parts.push(`PO ${ids.slice(0, 3).map((id) => `#${id}`).join(", ")}${ids.length > 3 ? ` +${ids.length - 3}` : ""}`);
  }
  if (parts.length === 0) return null;
  return <span className={cn("tabular block text-xs text-muted-foreground", className)}>{parts.join(" · ")}</span>;
}

function RiskDetail({ risk }: { risk: Risk }) {
  const { ask, isPending } = useAgent();
  const facts: { label: string; value: React.ReactNode }[] = [];

  if (risk.current_stock !== null) facts.push({ label: "On hand", value: risk.current_stock.toLocaleString("en-US") });
  if (risk.reorder_point !== null) facts.push({ label: "Reorder point", value: risk.reorder_point.toLocaleString("en-US") });
  if (risk.item_name) {
    facts.push({
      label: "Safety stock",
      value: risk.safety_stock === null ? <span className="italic text-sev-medium-ink">missing</span> : risk.safety_stock.toLocaleString("en-US"),
    });
    facts.push({
      label: "Suggested order",
      value:
        risk.recommended_order_quantity === null ? (
          <span className="italic text-sev-medium-ink">can&apos;t compute</span>
        ) : (
          `${risk.recommended_order_quantity.toLocaleString("en-US")} units`
        ),
    });
  }
  if (risk.value_at_risk > 0) facts.push({ label: "Exposure", value: formatMoney(risk.value_at_risk) });
  if (risk.urgency_days > 0) facts.push({ label: "Days late", value: risk.urgency_days.toLocaleString("en-US") });
  if (risk.supplier_on_time_rate !== null) facts.push({ label: "Supplier on-time", value: `${risk.supplier_on_time_rate.toFixed(1)}%` });
  if (risk.supplier_spend_share !== null) facts.push({ label: "Share of spend", value: `${risk.supplier_spend_share.toFixed(1)}%` });

  const subject = risk.item_name ?? risk.supplier_names[0] ?? risk.title;

  return (
    <div className="space-y-4 pr-4 pb-5 pl-[3.75rem]">
      <p className="max-w-3xl text-[0.8125rem] leading-relaxed text-muted-foreground">{risk.summary}</p>

      {facts.length > 0 && (
        <dl className="grid grid-cols-2 gap-x-6 gap-y-3 @md:grid-cols-3 @3xl:grid-cols-4">
          {facts.map((fact) => (
            <div key={fact.label}>
              <dt className="text-[0.6875rem] text-muted-foreground">{fact.label}</dt>
              <dd className="tabular mt-0.5 text-sm font-medium">{fact.value}</dd>
            </div>
          ))}
        </dl>
      )}

      <dl className="grid gap-x-6 gap-y-3 text-[0.8125rem] @2xl:grid-cols-2">
        {risk.supplier_names.length > 0 && (
          <div>
            <dt className="text-[0.6875rem] text-muted-foreground">Suppliers</dt>
            <dd className="mt-0.5">{risk.supplier_names.join(", ")}</dd>
          </div>
        )}
        {risk.purchase_order_ids.length > 0 && (
          <div>
            <dt className="text-[0.6875rem] text-muted-foreground">Purchase orders</dt>
            <dd className="figure mt-0.5 text-[0.8125rem]">{risk.purchase_order_ids.map((id) => `#${id}`).join(", ")}</dd>
          </div>
        )}
        {risk.inventory_status && (
          <div>
            <dt className="text-[0.6875rem] text-muted-foreground">Qualified alternatives</dt>
            <dd className="mt-0.5">
              {risk.qualified_suppliers.length > 0 ? risk.qualified_suppliers.join(", ") : "None on record"}
            </dd>
          </div>
        )}
        {risk.value_at_risk > 0 && (
          <div>
            <dt className="text-[0.6875rem] text-muted-foreground">How exposure is valued</dt>
            <dd className="mt-0.5 text-muted-foreground">{risk.value_at_risk_basis}</dd>
          </div>
        )}
      </dl>

      <DataQualityNote issues={risk.data_quality_issues} />

      <Button
        variant="outline"
        size="sm"
        disabled={isPending}
        onClick={() => ask(`What should I know about this risk: ${risk.title}? Check the purchase orders and stock for ${subject}.`, { reveal: true })}
      >
        <AgentMark size="sm" className="-ml-1.5 size-5 rounded-[5px]" /> Ask the agent about this
      </Button>
    </div>
  );
}

/** The register's rank, severity and title, as a heading for a finding. */
export function RiskHeadline({ risk, rank }: { risk: Risk; rank: number }) {
  return (
    <div className="flex items-start gap-3">
      <span className="figure w-6 shrink-0 pt-0.5 text-xs text-muted-foreground">{String(rank).padStart(2, "0")}</span>
      <div className="min-w-0">
        <div className="flex flex-wrap items-center gap-1.5">
          <SeverityBadge severity={risk.severity} />
          <InventoryStatusBadge status={risk.inventory_status} />
          <span className="text-xs text-muted-foreground">{riskTypeLabel(risk.risk_type)}</span>
        </div>
        <p className="mt-1.5 text-sm leading-snug font-medium text-pretty">{risk.title}</p>
        <RiskMeta risk={risk} className="mt-1" />
      </div>
    </div>
  );
}

// Values missing from the source data. Shown on the risk itself, because
// they change what the risk can claim (no quantity, no lateness).
export function DataQualityNote({ issues, className }: { issues: string[]; className?: string }) {
  if (issues.length === 0) return null;
  return (
    <ul className={cn("space-y-1 text-xs text-sev-medium-ink", className)}>
      {issues.map((issue) => (
        <li key={issue} className="flex gap-2">
          <span aria-hidden="true" className="mt-1.5 size-1 shrink-0 rounded-full bg-sev-medium" />
          <span>
            <span className="font-medium">Data gap:</span> {issue}
          </span>
        </li>
      ))}
    </ul>
  );
}
