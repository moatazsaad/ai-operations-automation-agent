// The append-only audit trail for one risk review, oldest first.
"use client";

import { useAuditEvents } from "@/hooks/use-risk-review";

const EVENT_LABEL: Record<string, string> = {
  run_started: "Review started",
  risk_analyzed: "Risk analysed",
  risk_analysis_failed: "Analysis failed",
  action_proposed: "Action proposed",
  action_proposal_invalid: "Proposal rejected by validation",
  action_proposal_duplicate: "Proposal skipped (already open)",
  run_completed: "Review completed",
  run_failed: "Review failed",
  run_notified: "Slack notified",
  run_notification_failed: "Slack notification failed",
  action_approved: "Action approved",
  action_rejected: "Action rejected",
  action_executed: "Action executed",
  action_execution_failed: "Action failed at execution",
  action_decision_conflict: "Repeat decision refused",
};

// One short line per event from the fields worth showing; never the raw JSON.
function summarize(detail: Record<string, unknown>): string {
  const parts: string[] = [];
  for (const key of ["risk_key", "action_type", "reason", "error", "reasoning_status", "note", "current_status"]) {
    const value = detail[key];
    if (typeof value === "string" && value) parts.push(value);
  }
  const corrections = detail["corrections"];
  if (Array.isArray(corrections) && corrections.length > 0) parts.push(corrections.join("; "));
  return parts.join(" · ");
}

export function AuditTrail({ runId }: { runId: number }) {
  const { data, isLoading, isError } = useAuditEvents(runId);

  if (isLoading) return <div className="loading-block h-40 rounded-xl" aria-label="Loading audit trail" />;
  if (isError || !data) return <p className="text-sm text-destructive">Could not load the audit trail.</p>;

  return (
    <div className="overflow-x-auto rounded-xl border border-hairline bg-surface">
      <table className="w-full text-left text-xs">
        <thead className="bg-muted/60 text-muted-foreground">
          <tr>
            <th className="px-3 py-2 font-medium">Time</th>
            <th className="px-3 py-2 font-medium">Event</th>
            <th className="px-3 py-2 font-medium">Actor</th>
            <th className="px-3 py-2 font-medium">Action</th>
            <th className="px-3 py-2 font-medium">Detail</th>
          </tr>
        </thead>
        <tbody>
          {data.map((event) => (
            <tr key={event.id} className="border-t border-hairline align-top">
              <td className="figure whitespace-nowrap px-3 py-2">{new Date(event.occurred_at).toLocaleTimeString()}</td>
              <td className="whitespace-nowrap px-3 py-2">{EVENT_LABEL[event.event_type] ?? event.event_type}</td>
              <td className="whitespace-nowrap px-3 py-2">
                {event.actor} <span className="text-muted-foreground">({event.actor_role})</span>
              </td>
              <td className="px-3 py-2 font-mono">{event.action_id ? `#${event.action_id}` : ""}</td>
              <td className="px-3 py-2 text-muted-foreground">{summarize(event.detail)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
