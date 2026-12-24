// The append-only audit trail for one risk review, oldest first, as a
// timeline: who did what, when, and to which action.
"use client";

import { RotateCw } from "lucide-react";
import { Button } from "@/components/ui/button";
import { EmptyState, Notice, Skeleton } from "@/components/ui/kit";
import { useAuditEvents } from "@/hooks/use-risk-review";
import { cn } from "@/lib/utils";

type Kind = "neutral" | "agent" | "good" | "bad" | "person";

const EVENT: Record<string, { label: string; kind: Kind }> = {
  run_started: { label: "Review started", kind: "person" },
  risk_analyzed: { label: "Risk analysed", kind: "agent" },
  risk_analysis_failed: { label: "Analysis failed", kind: "bad" },
  action_proposed: { label: "Action proposed", kind: "agent" },
  action_proposal_invalid: { label: "Proposal rejected by validation", kind: "bad" },
  action_proposal_duplicate: { label: "Proposal skipped (already open)", kind: "neutral" },
  run_completed: { label: "Review completed", kind: "neutral" },
  run_failed: { label: "Review failed", kind: "bad" },
  run_notified: { label: "Slack notified", kind: "neutral" },
  run_notification_failed: { label: "Slack notification failed", kind: "bad" },
  action_approved: { label: "Action approved", kind: "person" },
  action_rejected: { label: "Action rejected", kind: "person" },
  action_executed: { label: "Action executed", kind: "good" },
  action_execution_failed: { label: "Action failed at execution", kind: "bad" },
  action_decision_conflict: { label: "Repeat decision refused", kind: "neutral" },
};

const DOT: Record<Kind, string> = {
  neutral: "bg-surface border-border",
  agent: "bg-agent border-agent",
  good: "bg-positive border-positive",
  bad: "bg-sev-critical border-sev-critical",
  person: "bg-foreground border-foreground",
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
  const { data, isLoading, isError, refetch, isFetching } = useAuditEvents(runId);

  if (isLoading) {
    return (
      <div className="panel space-y-4 p-5" role="status" aria-label="Loading the audit trail">
        {[0, 1, 2, 3, 4].map((i) => (
          <div key={i} className="flex gap-3">
            <Skeleton className="size-3 rounded-full" />
            <Skeleton className="h-4 flex-1" style={{ maxWidth: `${70 - i * 8}%` }} />
          </div>
        ))}
      </div>
    );
  }
  if (isError || !data) {
    return (
      <Notice
        tone="error"
        title="Couldn't load the audit trail"
        action={
          <Button variant="outline" size="sm" onClick={() => refetch()} disabled={isFetching}>
            <RotateCw className={isFetching ? "animate-spin" : ""} /> Retry
          </Button>
        }
      />
    );
  }
  if (data.length === 0) {
    return (
      <div className="panel">
        <EmptyState title="No events recorded for this review" />
      </div>
    );
  }

  const dayOf = (iso: string) =>
    new Date(iso).toLocaleDateString(undefined, { weekday: "long", day: "numeric", month: "long" });
  return (
    <ol className="panel px-5 py-4">
      {data.map((event, index) => {
        const meta = EVENT[event.event_type] ?? { label: event.event_type, kind: "neutral" as Kind };
        const when = new Date(event.occurred_at);
        const day = dayOf(event.occurred_at);
        const showDay = index === 0 || day !== dayOf(data[index - 1].occurred_at);
        const detail = summarize(event.detail);
        return (
          <li key={event.id}>
            {showDay && <p className="eyebrow mb-3 text-muted-foreground">{day}</p>}
            <div className="relative grid grid-cols-[4.25rem_1rem_minmax(0,1fr)] gap-x-3">
              <time dateTime={event.occurred_at} className="tabular pt-px text-right text-xs text-muted-foreground">
                {when.toLocaleTimeString(undefined, { hour: "2-digit", minute: "2-digit", second: "2-digit" })}
              </time>
              <span className="relative flex justify-center" aria-hidden="true">
                {index < data.length - 1 && <span className="absolute top-3 -bottom-1 w-px bg-border" />}
                <span className={cn("relative mt-1 size-2.5 rounded-full border-2", DOT[meta.kind])} />
              </span>
              <div className="min-w-0 pb-4">
                <p className="text-[0.8125rem]">
                  <span className="font-medium">{meta.label}</span>
                  {event.action_id && <span className="figure ml-1.5 text-xs text-muted-foreground">#{event.action_id}</span>}
                </p>
                <p className="text-xs text-muted-foreground">
                  {event.actor} ({event.actor_role})
                </p>
                {detail && <p className="mt-0.5 text-xs break-words text-muted-foreground">{detail}</p>}
              </div>
            </div>
          </li>
        );
      })}
    </ol>
  );
}
