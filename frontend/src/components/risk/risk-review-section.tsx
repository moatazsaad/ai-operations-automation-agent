// The "AI Risk Review" section: the deterministic risk register, the latest
// AI review (analysis + proposed actions awaiting approval), and its audit
// trail.
//
// Everything here is readable by the demo account. Starting a review and
// approving/rejecting are operator-only - hidden for demo here, and refused
// with 403 by the server regardless.
"use client";

import { useState } from "react";
import { AlertTriangle, Loader2, Lock, Sparkles } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { useSession } from "@/hooks/use-session";
import { useRiskRegister, useRiskReview, useRiskReviews, useStartRiskReview } from "@/hooks/use-risk-review";
import { DataQualityNote, RiskHeadline, RiskRegisterList } from "./risk-register-list";
import { ActionCard } from "./action-card";
import { EvidenceBadge } from "./risk-badges";
import { AuditTrail } from "./audit-trail";
import type { EvidenceCheck, Finding, RiskAction, RiskReviewDetail } from "@/lib/types";

export function RiskReviewSection() {
  const { isOperator } = useSession();
  const register = useRiskRegister();
  const reviews = useRiskReviews();
  const start = useStartRiskReview();
  const [startedRunId, setStartedRunId] = useState<number | null>(null);
  const [tab, setTab] = useState<string>("register");

  const runId = startedRunId ?? reviews.data?.[0]?.id ?? null;
  const review = useRiskReview(runId);
  const awaiting = review.data?.actions.filter((a) => a.status === "proposed").length ?? 0;

  function startReview() {
    start.mutate(undefined, {
      onSuccess: (run) => {
        setStartedRunId(run.id);
        // The result is what the operator came for - show it.
        setTab("review");
      },
    });
  }

  return (
    <div className="space-y-5">
      {/* Status strip: the three stages of the workflow and where each stands. */}
      <div className="grid grid-cols-1 overflow-hidden rounded-2xl border border-hairline bg-hairline sm:grid-cols-3 sm:gap-px">
        <Stage
          step="Detect"
          title="Risk register"
          value={register.data ? register.data.length.toString() : register.isError ? "-" : null}
          note="Ranked by fixed rules. No model involved."
        />
        <Stage
          step="Investigate"
          title={runId ? `AI review #${runId}` : "AI review"}
          value={review.data ? `${review.data.analyzed_count}/${review.data.risk_count}` : runId === null && !reviews.isLoading ? "-" : null}
          note={
            review.data
              ? `analysed · ${review.data.llm_calls} model calls · ${review.data.status}`
              : "Top risks analysed with read-only tools."
          }
        />
        <Stage
          step="Approve"
          title="Awaiting approval"
          value={review.data ? awaiting.toString() : runId === null && !reviews.isLoading ? "0" : null}
          note="Validated proposals wait for an operator."
          highlight={awaiting > 0}
        />
      </div>

      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="max-w-2xl text-sm text-muted-foreground">
          An AI review investigates the highest-ranked risks and proposes actions from a fixed catalog. The system
          checks every proposal, and nothing runs until an operator approves it.
        </p>
        {isOperator ? (
          <Button onClick={startReview} disabled={start.isPending} size="lg" className="px-3.5">
            {start.isPending ? <Loader2 className="animate-spin" /> : <Sparkles />}
            {start.isPending ? "Reviewing..." : "Run AI risk review"}
          </Button>
        ) : (
          <p className="flex items-center gap-2 rounded-full border border-hairline px-3 py-1.5 text-xs text-muted-foreground">
            <Lock className="size-3.5" /> Starting a review is an operator action.
          </p>
        )}
      </div>

      {start.isPending && (
        <div className="relative overflow-hidden rounded-xl border border-primary/25 bg-primary/5 px-4 py-3 text-sm" role="status">
          <p className="flex items-center gap-2">
            <Loader2 className="size-4 animate-spin text-primary" />
            Analysing the highest-ranked risks. This can take up to about a minute and a half.
          </p>
          <span className="absolute inset-x-0 bottom-0 h-px overflow-hidden">
            <span className="absolute inset-y-0 w-1/3 bg-gradient-to-r from-transparent via-primary to-transparent [animation:scan_1.8s_ease-in-out_infinite] motion-reduce:hidden" />
          </span>
        </div>
      )}
      {start.isError && (
        <p className="rounded-xl border border-destructive/30 bg-destructive/8 px-4 py-3 text-sm text-destructive">
          Review failed to start: {start.error.message}
        </p>
      )}

      <Tabs value={tab} onValueChange={(value) => setTab(String(value))}>
        <TabsList className="h-auto flex-wrap">
          <TabsTrigger value="register" className="px-3">
            Risk register
          </TabsTrigger>
          <TabsTrigger value="review" className="px-3">
            AI review{runId ? ` #${runId}` : ""}
          </TabsTrigger>
          <TabsTrigger value="audit" disabled={!runId} className="px-3">
            Audit trail
          </TabsTrigger>
        </TabsList>

        <TabsContent value="register" className="mt-4">
          {register.isLoading ? (
            <ListSkeleton />
          ) : register.isError || !register.data ? (
            <ErrorNote>Could not load the risk register.</ErrorNote>
          ) : (
            <RiskRegisterList risks={register.data} />
          )}
        </TabsContent>

        <TabsContent value="review" className="mt-4">
          {!runId ? (
            <div className="rounded-xl border border-dashed border-hairline px-6 py-10 text-center">
              <p className="text-sm font-medium">No AI review has been run yet.</p>
              <p className="mt-1 text-xs text-muted-foreground">
                {isOperator
                  ? "Run one to have the agent investigate the top risks."
                  : "An operator can run one; its findings will appear here."}
              </p>
            </div>
          ) : review.isError ? (
            <ErrorNote>Could not load review #{runId}.</ErrorNote>
          ) : review.isLoading || !review.data ? (
            <ListSkeleton />
          ) : (
            <ReviewDetail run={review.data} canDecide={isOperator} />
          )}
        </TabsContent>

        <TabsContent value="audit" className="mt-4">
          {runId && <AuditTrail runId={runId} />}
        </TabsContent>
      </Tabs>
    </div>
  );
}

function Stage({
  step,
  title,
  value,
  note,
  highlight = false,
}: {
  step: string;
  title: string;
  value: string | null;
  note: string;
  highlight?: boolean;
}) {
  return (
    <div className="bg-surface p-5 max-sm:border-b max-sm:border-hairline max-sm:last:border-b-0">
      <p className="eyebrow text-muted-foreground">{step}</p>
      <div className="mt-2 flex items-baseline gap-3">
        <span className={`figure text-[1.75rem] leading-none font-medium ${highlight ? "text-primary" : ""}`}>
          {value ?? <span className="loading-block inline-block h-7 w-10 rounded align-middle" />}
        </span>
        <span className="text-sm font-medium">{title}</span>
      </div>
      <p className="mt-2 text-xs text-muted-foreground">{note}</p>
    </div>
  );
}

function ListSkeleton() {
  return (
    <div className="space-y-2" aria-hidden="true">
      {[0, 1, 2, 3].map((i) => (
        <div key={i} className="loading-block h-16 rounded-xl" />
      ))}
    </div>
  );
}

function ErrorNote({ children }: { children: React.ReactNode }) {
  return (
    <p className="rounded-xl border border-destructive/30 bg-destructive/8 px-4 py-3 text-sm text-destructive">{children}</p>
  );
}

function ReviewDetail({ run, canDecide }: { run: RiskReviewDetail; canDecide: boolean }) {
  const actionsById = new Map(run.actions.map((a) => [a.id, a]));
  const considered = run.findings.filter((f) => f.analysis_status !== "not_selected");
  const notSelected = run.findings.length - considered.length;
  const finished = run.finished_at ? new Date(run.finished_at).toLocaleString() : "in progress";

  return (
    <div className="space-y-3">
      <p className="figure text-xs text-muted-foreground">
        Review #{run.id} by {run.triggered_by} · {run.risk_count} risks · {run.analyzed_count} analysed ·{" "}
        {run.llm_calls} model calls · {run.status} {finished}
      </p>

      {run.status === "failed" && (
        <Banner>The review could not load its data ({run.error_code}). Nothing was analysed or proposed.</Banner>
      )}
      {run.status === "completed" && run.reasoning_status !== "complete" && (
        <Banner>
          {run.reasoning_status === "unavailable"
            ? "The AI analysis was unavailable for every risk in this review, so no actions were proposed."
            : "The AI analysis failed for some risks; no actions were proposed for those."}{" "}
          The risk register is unaffected - it does not depend on the model.
        </Banner>
      )}

      {considered.map((finding) => (
        <FindingCard
          key={finding.risk.risk_key}
          finding={finding}
          actions={finding.proposed_action_ids.map((id) => actionsById.get(id)).filter((a): a is RiskAction => !!a)}
          canDecide={canDecide}
        />
      ))}

      {notSelected > 0 && (
        <p className="text-xs text-muted-foreground">
          {notSelected} lower-ranked {notSelected === 1 ? "risk was" : "risks were"} not sent to the model in this
          review. They are listed in the risk register.
        </p>
      )}
    </div>
  );
}

function FindingCard({ finding, actions, canDecide }: { finding: Finding; actions: RiskAction[]; canDecide: boolean }) {
  return (
    <article className="overflow-hidden rounded-2xl border border-hairline bg-surface">
      <div className="space-y-1 border-b border-hairline px-4 py-3.5 sm:px-5">
        <RiskHeadline risk={finding.risk} rank={finding.rank} />
        {/* Runs stored before the field existed come back with [] (risk_models.Risk default). */}
        <div className="pl-8">
          <DataQualityNote issues={finding.risk.data_quality_issues} />
        </div>
      </div>

      <div className="space-y-3 px-4 py-4 sm:px-5">
        {finding.analysis ? (
          <div className="grid grid-cols-1 gap-4 md:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
            <div>
              <p className="eyebrow flex items-center gap-1.5 text-primary">
                <Sparkles className="size-3" /> Root cause · AI analysis
              </p>
              <p className="mt-1.5 text-sm leading-relaxed">{finding.analysis.root_cause}</p>
            </div>
            {finding.analysis.evidence.length > 0 && (
              <div>
                <p className="eyebrow text-muted-foreground">Evidence cited</p>
                <ul className="mt-1.5 space-y-1">
                  {finding.analysis.evidence.map((item) => (
                    <li key={item} className="flex gap-2 text-xs leading-relaxed text-muted-foreground">
                      <span aria-hidden="true" className="mt-1.5 size-1 shrink-0 rounded-full bg-muted-foreground/60" />
                      {item}
                    </li>
                  ))}
                </ul>
              </div>
            )}
            {finding.evidence_check && (
              <div className="md:col-span-2">
                <EvidenceCheckNote check={finding.evidence_check} />
              </div>
            )}
          </div>
        ) : (
          <p className="text-xs text-muted-foreground">
            {finding.analysis_status === "skipped" ? "Skipped: " : "Not analysed: "}
            {finding.analysis_error}
          </p>
        )}

        {finding.analysis && actions.length === 0 && (
          <p className="text-xs text-muted-foreground">
            No new action proposed - either none passed validation or an equivalent action is already open.
          </p>
        )}
        {actions.length > 0 && (
          <div className="space-y-2">
            {actions.map((action) => (
              <ActionCard key={action.id} action={action} canDecide={canDecide} />
            ))}
          </div>
        )}
      </div>
    </article>
  );
}

// Replaces the model's self-reported confidence, which didn't track whether
// an analysis was right (ch 18). Model text is rendered as text - React
// escapes it - and the labels come from code.
function EvidenceCheckNote({ check }: { check: EvidenceCheck }) {
  const hidden = check.flagged_total - check.flagged.length;
  return (
    <div className="space-y-2 text-xs">
      <p className="flex flex-wrap items-center gap-2 text-muted-foreground">
        <EvidenceBadge level={check.level} />
        <span>{check.reasons.join(" · ")}</span>
      </p>
      {check.flagged.length > 0 && (
        <div className="rounded-lg border border-sev-medium/40 bg-sev-medium/8 px-3 py-2">
          <p className="font-medium">Check before approving - not confirmed by the data:</p>
          <ul className="mt-1 list-disc space-y-0.5 pl-5">
            {check.flagged.map((f, i) => (
              <li key={`${f.where}-${i}`}>
                <span className="text-muted-foreground">{f.where}:</span> &ldquo;{f.text}&rdquo;{" "}
                <span className="text-muted-foreground">({STATUS_LABEL[f.status] ?? f.status})</span>
              </li>
            ))}
          </ul>
          {hidden > 0 && <p className="mt-1 text-muted-foreground">and {hidden} more.</p>}
        </div>
      )}
    </div>
  );
}

const STATUS_LABEL: Record<string, string> = {
  contradicted: "the data says otherwise",
  misattributed: "true of a different supplier, item or PO",
  unsupported: "not found in the data",
  wrong_comparison: "the stock figures say otherwise",
  claimed_action: "says an action already happened - nothing runs before approval",
  invented_deadline: "no such deadline in the data",
  nonexistent_data: "the system has no such data",
  commitment: "a commitment on the company's behalf",
  unknown_entity: "not a supplier or item in the data",
};

function Banner({ children }: { children: React.ReactNode }) {
  return (
    <p className="flex items-start gap-2 rounded-xl border border-sev-medium/40 bg-sev-medium/8 px-4 py-3 text-sm">
      <AlertTriangle className="mt-0.5 size-4 shrink-0 text-sev-medium" />
      <span>{children}</span>
    </p>
  );
}
