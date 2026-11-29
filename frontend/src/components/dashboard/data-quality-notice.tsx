// Values missing from the source data that the numbers below depend on.
// Renders nothing on a database built from schema.sql, which forbids these
// NULLs; the original database allows them (appendix B 4.13).
import { AlertTriangle } from "lucide-react";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import type { DataQualityIssue } from "@/lib/types";

const LABELS: Record<DataQualityIssue["issue"], string> = {
  missing_safety_stock: "No safety stock",
  missing_expected_delivery_date: "No expected delivery date",
  missing_supplier: "No supplier",
};

export function DataQualityNotice({ issues }: { issues: DataQualityIssue[] }) {
  if (issues.length === 0) return null;
  return (
    <Alert>
      <AlertTriangle />
      <AlertTitle>
        {issues.length} data gap{issues.length === 1 ? "" : "s"} - some figures below are incomplete
      </AlertTitle>
      <AlertDescription>
        <ul className="mt-1 space-y-0.5">
          {issues.map((issue) => (
            <li key={`${issue.issue}:${issue.reference}`} className="break-words">
              <span className="font-medium">{LABELS[issue.issue]}:</span> {issue.reference} - {issue.impact}
            </li>
          ))}
        </ul>
      </AlertDescription>
    </Alert>
  );
}
