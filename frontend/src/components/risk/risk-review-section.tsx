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
import { AuditTrail } from "./audit-trail";
import type { Finding, RiskAction, RiskReviewDetail } from "@/lib/types";

export function RiskReviewSection() {
  const { isOperator } = useSession();
  const register = useRiskRegister();
  const reviews = useRiskReviews();
  const start = useStartRiskReview();
  const [startedRunId, setStartedRunId] = useState<number | null>(null);

  const runId = startedRunId ?? reviews.data?.[0]?.id ?? null;
  const review = useRiskReview(runId);

  function startReview() {
    start.mutate(undefined, { onSuccess: (run) => setStartedRunId(run.id) });
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="max-w-3xl text-sm text-muted-foreground">
          Risks are detected and ranked by fixed rules, not by the model. An AI review then investigates the
          top risks with read-only tools and proposes actions from a fixed catalog; every action is checked by
          the system and waits for operator approval.
        </p>
        {isOperator ? (
          <Button onClick={startReview} disabled={start.isPending}>
            {start.isPending ? <Loader2 className="h-4 w-4 animate-spin" /> : <Sparkles className="h-4 w-4" />}
            {start.isPending ? "Reviewing..." : "Run AI risk review"}
          </Button>
        ) : (
          <p className="flex items-center gap-2 text-xs text-muted-foreground">
            <Lock className="h-3.5 w-3.5" /> Starting a review is an operator action.
          </p>
        )}
      </div>

      {start.isPending && (
        <p className="text-sm text-muted-foreground">
          Analysing the highest-ranked risks. This can take up to about a minute and a half.
        </p>
      )}
      {start.isError && <p className="text-sm text-destructive">Review failed to start: {start.error.message}</p>}

      <Tabs defaultValue="register">
        <TabsList className="h-auto flex-wrap">
          <TabsTrigger value="register">Risk register</TabsTrigger>
          <TabsTrigger value="review">AI review{runId ? ` #${runId}` : ""}</TabsTrigger>
          <TabsTrigger value="audit" disabled={!runId}>
            Audit trail
          </TabsTrigger>
        </TabsList>

        <TabsContent value="register" className="mt-4">
          {register.isLoading ? (
            <p className="text-sm text-muted-foreground">Loading risk register...</p>
          ) : register.isError || !register.data ? (
            <p className="text-sm text-destructive">Could not load the risk register.</p>
          ) : (
            <RiskRegisterList risks={register.data} />
          )}
        </TabsContent>

        <TabsContent value="review" className="mt-4">
          {!runId ? (
            <p className="rounded-lg border bg-card px-4 py-3 text-sm text-muted-foreground">
              No AI review has been run yet.
            </p>
          ) : review.isLoading || !review.data ? (
            <p className="text-sm text-muted-foreground">Loading review...</p>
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

function ReviewDetail({ run, canDecide }: { run: RiskReviewDetail; canDecide: boolean }) {
  const actionsById = new Map(run.actions.map((a) => [a.id, a]));
  const considered = run.findings.filter((f) => f.analysis_status !== "not_selected");
  const notSelected = run.findings.length - considered.length;
  const finished = run.finished_at ? new Date(run.finished_at).toLocaleString() : "in progress";

  return (
    <div className="space-y-3">
      <p className="text-xs text-muted-foreground">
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
    <div className="space-y-2 rounded-lg border bg-muted/20 p-3">
      <RiskHeadline risk={finding.risk} rank={finding.rank} />
      {/* Runs stored before the field existed come back with [] (risk_models.Risk default). */}
      <DataQualityNote issues={finding.risk.data_quality_issues} />

      {finding.analysis ? (
        <div className="space-y-1 text-sm">
          <p>
            <span className="font-medium">Root cause: </span>
            {finding.analysis.root_cause}{" "}
            <span className="text-xs text-muted-foreground">(model confidence: {finding.analysis.confidence})</span>
          </p>
          {finding.analysis.evidence.length > 0 && (
            <ul className="list-disc pl-5 text-xs text-muted-foreground">
              {finding.analysis.evidence.map((item) => (
                <li key={item}>{item}</li>
              ))}
            </ul>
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
      {actions.map((action) => (
        <ActionCard key={action.id} action={action} canDecide={canDecide} />
      ))}
    </div>
  );
}

function Banner({ children }: { children: React.ReactNode }) {
  return (
    <p className="flex items-start gap-2 rounded-lg border border-[#eda100]/50 bg-[#eda100]/10 px-4 py-3 text-sm">
      <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-[#8a5e00] dark:text-[#f5c04d]" />
      <span>{children}</span>
    </p>
  );
}
