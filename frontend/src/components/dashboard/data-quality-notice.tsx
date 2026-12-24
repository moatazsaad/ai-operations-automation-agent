// Values missing from the source data that the numbers below depend on.
// Renders nothing on a database built from schema.sql, which forbids these
// NULLs; the original database allows them (appendix B 4.13).
"use client";

import { useState } from "react";
import { AlertTriangle, ChevronDown } from "lucide-react";
import type { DataQualityIssue } from "@/lib/types";
import { cn } from "@/lib/utils";

const LABELS: Record<DataQualityIssue["issue"], string> = {
  missing_safety_stock: "No safety stock",
  missing_expected_delivery_date: "No expected delivery date",
  missing_supplier: "No supplier",
};

export function DataQualityNotice({ issues }: { issues: DataQualityIssue[] }) {
  const [open, setOpen] = useState(issues.length <= 3);
  if (issues.length === 0) return null;

  return (
    <div role="note" className="rounded-lg border border-sev-medium/45 bg-sev-medium/10 text-sm">
      <button
        type="button"
        onClick={() => setOpen((o) => !o)}
        aria-expanded={open}
        className="flex w-full items-center gap-3 px-4 py-3 text-left"
      >
        <AlertTriangle aria-hidden="true" className="size-4 shrink-0 text-sev-medium-ink" />
        <span className="min-w-0 flex-1 font-medium">
          {issues.length} data gap{issues.length === 1 ? "" : "s"} - some figures are incomplete
        </span>
        <ChevronDown aria-hidden="true" className={cn("size-4 shrink-0 text-muted-foreground transition-transform", open && "rotate-180")} />
      </button>
      {open && (
        <ul className="space-y-1 border-t border-sev-medium/30 px-4 py-3 pl-11">
          {issues.map((issue) => (
            <li key={`${issue.issue}:${issue.reference}`} className="break-words text-muted-foreground">
              <span className="font-medium text-foreground">{LABELS[issue.issue]}:</span> {issue.reference} - {issue.impact}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
