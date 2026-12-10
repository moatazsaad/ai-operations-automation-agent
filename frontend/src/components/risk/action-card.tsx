// One proposed action from a risk review, with the human approval step.
//
// The buttons are a convenience, not the control: the server allows only
// the operator to decide, and only once (a repeat gets 409). The UI hides
// the buttons for the demo role and disables them while a decision is in
// flight so a double-click doesn't even produce the 409.
"use client";

import { useState } from "react";
import { Check, Loader2, Lock, X } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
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

const ACTION_LABEL: Record<string, string> = {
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

  function confirm() {
    if (!pending) return;
    decide.mutate(
      { actionId: action.id, decision: pending, note: note.trim() || undefined },
      { onSettled: () => setPending(null) }
    );
  }

  return (
    <div
      className={`rounded-xl border px-4 py-3 text-sm ${
        action.status === "proposed" ? "border-primary/30 bg-primary/[0.04]" : "border-hairline bg-background/60"
      }`}
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-2">
          <ActionStatusBadge status={action.status} />
          <span className="text-xs text-muted-foreground">
            {ACTION_LABEL[action.action_type] ?? action.action_type}
          </span>
        </div>
        <span className="font-mono text-xs text-muted-foreground">#{action.id}</span>
      </div>

      <p className="mt-2 font-medium">{action.title}</p>
      <p className="mt-1 text-muted-foreground">
        <span className="font-medium text-foreground">Why: </span>
        {action.rationale}
      </p>

      <ActionDetails action={action} />
      <ActionResult action={action} />

      {decide.isError && <p className="mt-2 text-destructive">{decide.error.message}</p>}

      {action.status === "proposed" &&
        (canDecide ? (
          <div className="mt-3 flex flex-wrap items-center gap-2">
            <Button size="sm" onClick={() => setPending("approve")} disabled={decide.isPending}>
              <Check className="h-4 w-4" /> Approve
            </Button>
            <Button size="sm" variant="outline" onClick={() => setPending("reject")} disabled={decide.isPending}>
              <X className="h-4 w-4" /> Reject
            </Button>
            <span className="text-xs text-muted-foreground">{ACTION_EFFECT[action.action_type]}</span>
          </div>
        ) : (
          <p className="mt-3 flex items-center gap-2 text-xs text-muted-foreground">
            <Lock className="h-3.5 w-3.5" /> Awaiting operator approval. The demo account can view but not decide.
          </p>
        ))}

      <Dialog open={pending !== null} onOpenChange={(open) => !open && !decide.isPending && setPending(null)}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>{pending === "approve" ? "Approve and execute?" : "Reject this action?"}</DialogTitle>
            <DialogDescription>
              {action.title}.{" "}
              {pending === "approve"
                ? `${ACTION_EFFECT[action.action_type] ?? ""} It is re-checked against current data first.`
                : "It will not be executed, and a later review may propose it again."}
            </DialogDescription>
          </DialogHeader>
          <Textarea
            value={note}
            onChange={(e) => setNote(e.target.value)}
            maxLength={500}
            placeholder="Optional note for the audit trail"
            aria-label="Decision note"
          />
          <DialogFooter>
            <Button variant="outline" onClick={() => setPending(null)} disabled={decide.isPending}>
              Cancel
            </Button>
            <Button onClick={confirm} disabled={decide.isPending} variant={pending === "reject" ? "destructive" : "default"}>
              {decide.isPending && <Loader2 className="h-4 w-4 animate-spin" />}
              {pending === "approve" ? "Approve" : "Reject"}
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

function ActionDetails({ action }: { action: RiskAction }) {
  const p = action.params;
  switch (action.action_type) {
    case "escalate_supplier_delay":
      return (
        <div className="mt-2 rounded-md border bg-muted/40 px-3 py-2">
          <p className="text-xs text-muted-foreground">
            Draft to {text(p.supplier_name)} ·{" "}
            {/* Escalations proposed before stage 6 have no request and a model-written body. */}
            {p.request ? "written by the system from the purchase order data" : "written by the AI model"}
          </p>
          <p className="mt-1 font-medium">{text(p.subject)}</p>
          <p className="mt-1 whitespace-pre-wrap">{text(p.body)}</p>
        </div>
      );
    case "raise_reorder_requisition":
      return (
        <p className="mt-2 text-xs text-muted-foreground">
          Quantity {text(p.quantity)} (computed by the system) · Suggested supplier:{" "}
          {text(p.suggested_supplier) || "buyer to select"}
        </p>
      );
    case "recommend_alternative_supplier":
      return (
        <p className="mt-2 text-xs text-muted-foreground">
          {text(p.current_supplier_name)} → {text(p.alternative_supplier_name)} (qualified: delivered this item on
          time before, no current delay)
        </p>
      );
    case "flag_supplier_for_review":
      return <p className="mt-2 text-xs text-muted-foreground">Reason: {text(p.reason)}</p>;
    case "notify_operations_channel":
      return (
        <p className="mt-2 text-xs text-muted-foreground">
          Posts the risk title and summary, written by the system from current data. No AI-written text is sent.
        </p>
      );
    default:
      return null;
  }
}

function ActionResult({ action }: { action: RiskAction }) {
  if (action.status === "proposed") return null;
  const who = action.decided_by ? `${action.decided_by} (${action.decided_role})` : "unknown";
  return (
    <div className="mt-2 space-y-1 text-xs text-muted-foreground">
      <p>
        {action.status === "rejected" ? "Rejected" : "Approved"} by {who}
        {action.decided_at && ` at ${new Date(action.decided_at).toLocaleString()}`}
        {action.decision_note && ` - "${action.decision_note}"`}
      </p>
      {action.status === "failed" && action.error_message && (
        <p className="text-destructive">Not executed: {action.error_message}</p>
      )}
      {action.status === "executed" && action.outcome && "document_path" in action.outcome && (
        <p>Document written: {text(action.outcome.document_path)}</p>
      )}
    </div>
  );
}
