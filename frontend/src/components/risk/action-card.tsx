// One proposed action from a risk review, with the human approval step.
//
// The buttons are a convenience, not the control: the server allows only
// the operator to decide, and only once (a repeat gets 409). The UI hides
// the buttons for the demo role and disables them while a decision is in
// flight so a double-click doesn't even produce the 409.
"use client";

import { useState } from "react";
import { Check, FileText, Info, Loader2, Lock, X } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { Notice } from "@/components/ui/kit";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { ActionStatusBadge } from "./risk-badges";
import { useDecideAction } from "@/hooks/use-risk-review";
import type { RiskAction } from "@/lib/types";
import { cn } from "@/lib/utils";

export const ACTION_LABEL: Record<string, string> = {
  escalate_supplier_delay: "Supplier escalation (draft)",
  raise_reorder_requisition: "Purchase requisition",
  recommend_alternative_supplier: "Alternative supplier",
  flag_supplier_for_review: "Supplier review flag",
  notify_operations_channel: "Slack notification",
};

// What executing each type actually does - shown before approval so the
// operator knows nothing irreversible happens.
const ACTION_EFFECT: Record<string, string> = {
  escalate_supplier_delay: "Writes a draft escalation document. Nothing is sent.",
  raise_reorder_requisition: "Writes a requisition document for the ERP. No purchase order is created.",
  recommend_alternative_supplier: "Writes a sourcing recommendation. Existing purchase orders are unchanged.",
  flag_supplier_for_review: "Records the supplier on the review watchlist.",
  notify_operations_channel: "Posts one system-written message to the operations Slack channel.",
};

export function ActionCard({ action, canDecide }: { action: RiskAction; canDecide: boolean }) {
  const [pending, setPending] = useState<"approve" | "reject" | null>(null);
  const [note, setNote] = useState("");
  const decide = useDecideAction(action.run_id);
  const proposed = action.status === "proposed";

  function confirm() {
    if (!pending) return;
    decide.mutate(
      { actionId: action.id, decision: pending, note: note.trim() || undefined },
      { onSettled: () => setPending(null) }
    );
  }

  return (
    <div
      className={cn(
        "rounded-lg border text-sm transition-colors",
        proposed ? "border-agent/30 bg-surface shadow-[0_0_0_3px_color-mix(in_oklch,var(--agent)_6%,transparent)]" : "border-hairline bg-sunken/50"
      )}
    >
      <div className="px-4 pt-3 pb-3.5">
        <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
          <ActionStatusBadge status={action.status} />
          <span className="text-xs text-muted-foreground">{ACTION_LABEL[action.action_type] ?? action.action_type}</span>
          <span className="figure ml-auto text-[0.6875rem] text-muted-foreground">#{action.id}</span>
        </div>

        <p className="mt-2 font-medium text-pretty">{action.title}</p>
        <p className="mt-1 text-[0.8125rem] leading-relaxed text-muted-foreground text-pretty">
          <span className="font-medium text-foreground/80">Why: </span>
          {action.rationale}
        </p>

        <ActionDetails action={action} />
        <ActionResult action={action} />

        {decide.isError && (
          <Notice tone="error" className="mt-3">
            {decide.error.message}
          </Notice>
        )}
      </div>

      {proposed &&
        (canDecide ? (
          <div className="flex flex-wrap items-center gap-x-4 gap-y-2.5 border-t border-hairline bg-sunken/60 px-4 py-2.5">
            <p className="flex min-w-0 flex-1 basis-56 items-start gap-1.5 text-xs text-muted-foreground">
              <Info aria-hidden="true" className="mt-px size-3.5 shrink-0" />
              {ACTION_EFFECT[action.action_type]}
            </p>
            <div className="flex gap-2">
              <Button size="sm" variant="outline" onClick={() => setPending("reject")} disabled={decide.isPending}>
                <X /> Reject
              </Button>
              <Button size="sm" onClick={() => setPending("approve")} disabled={decide.isPending}>
                <Check /> Approve
              </Button>
            </div>
          </div>
        ) : (
          <p className="flex items-center gap-2 border-t border-hairline bg-sunken/60 px-4 py-2.5 text-xs text-muted-foreground">
            <Lock aria-hidden="true" className="size-3.5 shrink-0" /> Waiting for an operator. This account can view
            but not decide.
          </p>
        ))}

      <Dialog open={pending !== null} onOpenChange={(open) => !open && !decide.isPending && setPending(null)}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>{pending === "approve" ? "Approve and execute this action?" : "Reject this action?"}</DialogTitle>
            <DialogDescription>
              <span className="font-medium text-foreground">{action.title}.</span>{" "}
              {pending === "approve"
                ? `${ACTION_EFFECT[action.action_type] ?? ""} It's re-checked against current data first.`
                : "It won't be executed, and a later review may propose it again."}
            </DialogDescription>
          </DialogHeader>
          <div className="space-y-1.5">
            <label htmlFor={`note-${action.id}`} className="text-[0.8125rem] font-medium">
              Note for the audit trail <span className="font-normal text-muted-foreground">(optional)</span>
            </label>
            <Textarea
              id={`note-${action.id}`}
              value={note}
              onChange={(e) => setNote(e.target.value)}
              maxLength={500}
              placeholder={pending === "approve" ? "e.g. Confirmed with the buyer" : "e.g. Already being handled"}
            />
          </div>
          <DialogFooter>
            <Button variant="outline" onClick={() => setPending(null)} disabled={decide.isPending}>
              Cancel
            </Button>
            <Button onClick={confirm} disabled={decide.isPending} variant={pending === "reject" ? "destructive" : "default"}>
              {decide.isPending && <Loader2 className="animate-spin" />}
              {pending === "approve" ? "Approve and execute" : "Reject action"}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}

function text(value: unknown): string {
  return typeof value === "string" ? value : value == null ? "" : String(value);
}

function Detail({ children }: { children: React.ReactNode }) {
  return <p className="mt-2 text-xs leading-relaxed text-muted-foreground">{children}</p>;
}

function ActionDetails({ action }: { action: RiskAction }) {
  const p = action.params;
  switch (action.action_type) {
    case "escalate_supplier_delay":
      return (
        <figure className="mt-3 overflow-hidden rounded-md border border-hairline bg-sunken">
          <figcaption className="flex flex-wrap items-center justify-between gap-2 border-b border-hairline px-3 py-2 text-xs">
            <span>
              <span className="text-muted-foreground">To </span>
              <span className="font-medium">{text(p.supplier_name)}</span>
            </span>
            <span className="text-muted-foreground">
              {/* Escalations proposed before stage 6 have no request and a model-written body. */}
              {p.request ? "Written by the system from PO data" : "Written by the AI model"}
            </span>
          </figcaption>
          <div className="px-3 py-2.5">
            <p className="text-[0.8125rem] font-medium">{text(p.subject)}</p>
            <p className="mt-1.5 text-[0.8125rem] leading-relaxed whitespace-pre-wrap text-foreground/85">{text(p.body)}</p>
          </div>
        </figure>
      );
    case "raise_reorder_requisition":
      return (
        <Detail>
          Quantity <span className="tabular font-medium text-foreground">{text(p.quantity)}</span> (computed by the
          system) · Suggested supplier: {text(p.suggested_supplier) || "buyer to select"}
        </Detail>
      );
    case "recommend_alternative_supplier":
      return (
        <Detail>
          {text(p.current_supplier_name)} → <span className="font-medium text-foreground">{text(p.alternative_supplier_name)}</span>{" "}
          (qualified: delivered this item on time before, no current delay)
        </Detail>
      );
    case "flag_supplier_for_review":
      return <Detail>Reason: {text(p.reason)}</Detail>;
    case "notify_operations_channel":
      return <Detail>Posts the risk title and summary, written by the system from current data. No AI-written text is sent.</Detail>;
    default:
      return null;
  }
}

function ActionResult({ action }: { action: RiskAction }) {
  if (action.status === "proposed") return null;
  const who = action.decided_by ? `${action.decided_by} (${action.decided_role})` : "unknown";
  return (
    <div className="mt-3 space-y-1 border-t border-hairline pt-2.5 text-xs text-muted-foreground">
      <p>
        {action.status === "rejected" ? "Rejected" : "Approved"} by <span className="text-foreground">{who}</span>
        {action.decided_at && ` · ${new Date(action.decided_at).toLocaleString()}`}
      </p>
      {action.decision_note && <p className="italic">&ldquo;{action.decision_note}&rdquo;</p>}
      {action.status === "failed" && action.error_message && (
        <p className="text-sev-critical-ink">Not executed: {action.error_message}</p>
      )}
      {action.status === "executed" && action.outcome && "document_path" in action.outcome && (
        <p className="flex items-center gap-1.5">
          <FileText aria-hidden="true" className="size-3.5" />
          <span className="figure break-all">{text(action.outcome.document_path)}</span>
        </p>
      )}
    </div>
  );
}
