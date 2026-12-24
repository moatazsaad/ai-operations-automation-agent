// The Risks view: the deterministic risk register, the AI review (analysis
// and proposed actions awaiting approval), and its audit trail - laid out as
// the three steps of the workflow: detect, investigate, approve.
//
// Everything here is readable by the demo account. Starting a review and
// approving/rejecting are operator-only - hidden for demo here, and refused
// with 403 by the server regardless.
"use client";

import { useEffect, useState } from "react";
import { useMutationState } from "@tanstack/react-query";
import { ChevronDown, ChevronRight, History, Lock, RotateCw, SearchCheck } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Count, EmptyState, Notice, Skeleton } from "@/components/ui/kit";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { ViewHeader } from "@/components/shell/view-header";
import { AgentMark } from "@/components/agent/agent-mark";
import { useSession } from "@/hooks/use-session";
import { useView, type RiskTab } from "@/hooks/use-view";
import {
  START_REVIEW_KEY,
  useReviewRunning,
  useRiskRegister,
  useRiskReview,
  useRiskReviews,
  useStartRiskReview,
} from "@/hooks/use-risk-review";
import { DataQualityNote, RiskHeadline, RiskRegisterList } from "./risk-register-list";
import { ActionCard } from "./action-card";
import { EvidenceBadge } from "./risk-badges";
import { AuditTrail } from "./audit-trail";
import { pluralize } from "@/lib/format";
import type { EvidenceCheck, Finding, RiskAction, RiskReviewDetail, RiskReviewSummary } from "@/lib/types";
import { cn } from "@/lib/utils";

export function RiskReviewSection() {
  const { isOperator } = useSession();
  const { riskIntent, clearRiskIntent } = useView();
  const register = useRiskRegister();
  const reviews = useRiskReviews();
  const start = useStartRiskReview();
  const running = useReviewRunning();
  const [chosenRunId, setChosenRunId] = useState<number | null>(null);
  const [tab, setTab] = useState<RiskTab>(riskIntent?.riskTab ?? "register");
  const [focusKey] = useState<string | null>(riskIntent?.riskKey ?? null);

  // The intent was read into state above; drop it so it isn't replayed.
  useEffect(() => {
    if (riskIntent) clearRiskIntent();
  }, [riskIntent, clearRiskIntent]);

  // A newer intent while already on this view (e.g. Today's "Review actions"
  // link clicked with Risks open in another state) switches the tab.
  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- an external request to change tab
    if (riskIntent?.riskTab) setTab(riskIntent.riskTab);
  }, [riskIntent]);

  const runId = chosenRunId ?? reviews.data?.[0]?.id ?? null;
  const review = useRiskReview(runId);
  const awaiting = review.data?.actions.filter((a) => a.status === "proposed").length ?? 0;
  const critical = register.data?.filter((r) => r.severity === "critical").length ?? 0;

  function startReview() {
    start.mutate(undefined, {
      onSuccess: (run) => {
        setChosenRunId(run.id);
        // The result is what the operator came for - show it.
        setTab("review");
      },
    });
  }

  const reviewsUnavailable = reviews.isError;

  return (
    <>
      <ViewHeader
        title="Risks"
        description="Rules find and rank the risks. The agent investigates the top ones and proposes actions. An operator decides, and every step is audited."
        actions={
          isOperator ? (
            <Button variant="agent" onClick={startReview} disabled={running}>
              {running ? <AgentMark size="sm" active className="-ml-1 size-5 bg-transparent shadow-none" /> : <SearchCheck />}
              {running ? "Reviewing…" : "Run AI review"}
            </Button>
          ) : (
            <p className="flex items-center gap-2 rounded-lg border border-border bg-surface px-3 py-2 text-xs text-muted-foreground">
              <Lock aria-hidden="true" className="size-3.5" /> Starting a review is an operator action
            </p>
          )
        }
      />

      <div className="space-y-5">
        <ol className="grid grid-cols-3 gap-2 @3xl:grid-cols-[1fr_auto_1fr_auto_1fr] @3xl:items-stretch @3xl:gap-0">
          <Stage
            step={1}
            label="Detect"
            active={tab === "register"}
            onSelect={() => setTab("register")}
            value={register.data ? pluralize(register.data.length, "risk") : register.isError ? "Unavailable" : null}
            note={register.data ? `${critical} critical · ranked by fixed rules, no model` : "Ranked by fixed rules, no model"}
          />
          <StageArrow />
          <Stage
            step={2}
            label="Investigate"
            active={tab === "review"}
            onSelect={() => setTab("review")}
            agent
            value={
              review.data
                ? `${review.data.analyzed_count} of ${review.data.risk_count} analysed`
                : reviewsUnavailable
                  ? "Unavailable"
                  : runId === null && !reviews.isLoading
                    ? "No review yet"
                    : null
            }
            note={
              review.data
                ? `Review #${review.data.id} · ${pluralize(review.data.llm_calls, "model call")}`
                : "The agent analyses the top risks"
            }
          />
          <StageArrow />
          <Stage
            step={3}
            label="Approve"
            active={tab === "audit"}
            onSelect={() => setTab(awaiting > 0 ? "review" : "audit")}
            highlight={awaiting > 0}
            value={review.data ? (awaiting > 0 ? `${awaiting} awaiting you` : "Nothing waiting") : reviewsUnavailable ? "-" : runId === null && !reviews.isLoading ? "Nothing waiting" : null}
            note="Validated proposals wait for an operator"
          />
        </ol>

        {running && <RunningBanner />}
        {start.isError && (
          <Notice tone="error" title="The review didn't start">
            {start.error.message}
          </Notice>
        )}

        <Tabs value={tab} onValueChange={(value) => setTab(value as RiskTab)}>
          <div className="scrollbar-none -mx-4 overflow-x-auto px-4 sm:mx-0 sm:px-0">
            <TabsList className="min-w-full">
              <TabsTrigger value="register">
                Risk register {register.data && <Count>{register.data.length}</Count>}
              </TabsTrigger>
              <TabsTrigger value="review">
                AI review {awaiting > 0 && <span className="tabular rounded-full bg-agent px-1.5 text-[0.6875rem] text-agent-foreground">{awaiting}</span>}
              </TabsTrigger>
              <TabsTrigger value="audit" disabled={!runId}>
                Audit trail
              </TabsTrigger>
            </TabsList>
          </div>

          <TabsContent value="register" className="pt-5">
            {register.isLoading ? (
              <ListSkeleton />
            ) : register.isError || !register.data ? (
              <Notice
                tone="error"
                title="Couldn't load the risk register"
                action={<RetryButton onRetry={() => register.refetch()} busy={register.isFetching} />}
              />
            ) : (
              <RiskRegisterList risks={register.data} focusKey={focusKey} />
            )}
          </TabsContent>

          <TabsContent value="review" className="pt-5">
            {reviewsUnavailable ? (
              <Notice
                tone="error"
                title="Review history couldn't be loaded"
                action={<RetryButton onRetry={() => reviews.refetch()} busy={reviews.isFetching} />}
              >
                The risk register above doesn&apos;t depend on it and is unaffected.
              </Notice>
            ) : reviews.isLoading ? (
              <ListSkeleton />
            ) : !runId ? (
              <div className="panel">
                <EmptyState
                  icon={History}
                  title="No AI review has been run yet"
                  action={
                    isOperator ? (
                      <Button variant="agent" size="sm" onClick={startReview} disabled={running}>
                        <SearchCheck /> Run the first review
                      </Button>
                    ) : undefined
                  }
                >
                  {isOperator
                    ? "A review has the agent investigate the top-ranked risks and propose actions for you to approve."
                    : "An operator can run one; its findings will appear here."}
                </EmptyState>
              </div>
            ) : review.isError ? (
              <Notice
                tone="error"
                title={`Couldn't load review #${runId}`}
                action={<RetryButton onRetry={() => review.refetch()} busy={review.isFetching} />}
              />
            ) : review.isLoading || !review.data ? (
              <ListSkeleton />
            ) : (
              <ReviewDetail
                run={review.data}
                runs={reviews.data ?? []}
                onPickRun={setChosenRunId}
                canDecide={isOperator}
              />
            )}
          </TabsContent>

          <TabsContent value="audit" className="pt-5">
            {runId && <AuditTrail runId={runId} />}
          </TabsContent>
        </Tabs>
      </div>
    </>
  );
}

function RetryButton({ onRetry, busy }: { onRetry: () => void; busy: boolean }) {
  return (
    <Button variant="outline" size="sm" onClick={onRetry} disabled={busy}>
      <RotateCw className={busy ? "animate-spin" : ""} /> Retry
    </Button>
  );
}

function Stage({
  step,
  label,
  value,
  note,
  active,
  onSelect,
  highlight = false,
  agent = false,
}: {
  step: number;
  label: string;
  value: string | null;
  note: string;
  active: boolean;
  onSelect: () => void;
  highlight?: boolean;
  agent?: boolean;
}) {
  return (
    <li className="min-w-0">
      <button
        type="button"
        onClick={onSelect}
        aria-current={active ? "step" : undefined}
        className={cn(
          "panel flex h-full w-full flex-col items-start px-3 py-3 text-left transition-[box-shadow,border-color] hover:border-border @xl:px-4 @xl:py-3.5",
          active && "border-foreground/25 shadow-[0_0_0_1px_color-mix(in_oklch,var(--foreground)_12%,transparent)]",
          highlight && "border-agent/40 shadow-[0_0_0_3px_color-mix(in_oklch,var(--agent)_8%,transparent)]"
        )}
      >
        <span className="flex items-center gap-2 text-xs text-muted-foreground">
          <span
            className={cn(
              "figure flex size-[18px] items-center justify-center rounded-full border text-[0.625rem]",
              active ? "border-foreground bg-foreground text-background" : "border-border"
            )}
          >
            {step}
          </span>
          {label}
          {agent && <span className="hidden rounded bg-agent/12 px-1 text-[0.625rem] font-medium text-agent-ink @xl:inline">AI</span>}
        </span>
        <span className={cn("mt-2 text-[0.9375rem] leading-tight font-semibold tracking-[-0.015em] @xl:text-lg", highlight && "text-agent-ink")}>
          {value ?? <Skeleton className="mt-1 h-5 w-28" />}
        </span>
        <span className="mt-1 hidden text-xs text-muted-foreground @xl:block">{note}</span>
      </button>
    </li>
  );
}

function StageArrow() {
  return (
    <li aria-hidden="true" className="hidden items-center px-1.5 text-muted-foreground/60 @3xl:flex">
      <ChevronRight className="size-4" />
    </li>
  );
}

// Elapsed time is real (from when the request was sent), not a fake
// progress bar - the server reports nothing until the review finishes.
function RunningBanner() {
  const submittedAt = useMutationState({
    filters: { mutationKey: START_REVIEW_KEY, status: "pending" },
    select: (mutation) => mutation.state.submittedAt,
  })[0];
  const [now, setNow] = useState(() => Date.now());

  useEffect(() => {
    const id = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(id);
  }, []);

  const seconds = submittedAt ? Math.max(0, Math.floor((now - submittedAt) / 1000)) : 0;

  return (
    <div className="relative overflow-hidden rounded-lg border border-agent/30 bg-agent/[0.05] px-4 py-3" role="status">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
        <AgentMark size="sm" active />
        <p className="text-sm font-medium">The agent is investigating the highest-ranked risks</p>
        <p className="tabular ml-auto text-xs text-muted-foreground" aria-hidden="true">
          {Math.floor(seconds / 60)}:{String(seconds % 60).padStart(2, "0")} elapsed · usually under 1:30
        </p>
      </div>
      <p className="mt-1 pl-9 text-xs text-muted-foreground">
        You can keep working in other views; the result will be waiting here.
      </p>
      <span className="absolute inset-x-0 bottom-0 h-px overflow-hidden" aria-hidden="true">
        <span className="animate-scan absolute inset-y-0 w-1/3 bg-gradient-to-r from-transparent via-agent to-transparent" />
      </span>
    </div>
  );
}

function ListSkeleton() {
  return (
    <div className="panel divide-y divide-hairline" role="status" aria-label="Loading">
      {[0, 1, 2, 3, 4].map((i) => (
        <div key={i} className="flex gap-4 px-4 py-4">
          <Skeleton className="h-4 w-6" />
          <div className="flex-1 space-y-2">
            <Skeleton className="h-4 w-24" />
            <Skeleton className="h-4" style={{ width: `${82 - i * 9}%` }} />
          </div>
        </div>
      ))}
    </div>
  );
}

function ReviewDetail({
  run,
  runs,
  onPickRun,
  canDecide,
}: {
  run: RiskReviewDetail;
  runs: RiskReviewSummary[];
  onPickRun: (id: number) => void;
  canDecide: boolean;
}) {
  const [onlyAwaiting, setOnlyAwaiting] = useState(false);
  const actionsById = new Map(run.actions.map((a) => [a.id, a]));
  const considered = run.findings.filter((f) => f.analysis_status !== "not_selected");
  const notSelected = run.findings.length - considered.length;
  const awaiting = run.actions.filter((a) => a.status === "proposed").length;
  const shown = onlyAwaiting
    ? considered.filter((f) => f.proposed_action_ids.some((id) => actionsById.get(id)?.status === "proposed"))
    : considered;

  const started = new Date(run.started_at).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" });
  const stats: [string, string][] = [
    ["Started", started],
    ["By", run.triggered_by],
    ["Analysed", `${run.analyzed_count} of ${run.risk_count}`],
    ["Model calls", String(run.llm_calls)],
    ["Status", run.status === "completed" && run.reasoning_status !== "complete" ? `completed, ${run.reasoning_status}` : run.status],
  ];

  return (
    <div className="space-y-4">
      <div className="panel flex flex-wrap items-center gap-x-6 gap-y-3 px-4 py-3">
        <label className="relative">
          <span className="sr-only">Choose a review</span>
          <select
            value={run.id}
            onChange={(e) => onPickRun(Number(e.target.value))}
            className="h-8 appearance-none rounded-md border border-input bg-surface pr-8 pl-2.5 text-[0.8125rem] font-medium outline-none focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/20"
          >
            {runs.map((r, i) => (
              <option key={r.id} value={r.id}>
                Review #{r.id}
                {i === 0 ? " (latest)" : ` · ${new Date(r.started_at).toLocaleDateString()}`}
              </option>
            ))}
          </select>
          <ChevronDown aria-hidden="true" className="pointer-events-none absolute top-1/2 right-2.5 size-3.5 -translate-y-1/2 text-muted-foreground" />
        </label>
        <dl className="flex flex-wrap gap-x-6 gap-y-2">
          {stats.map(([label, value]) => (
            <div key={label}>
              <dt className="text-[0.6875rem] text-muted-foreground">{label}</dt>
              <dd className="tabular text-[0.8125rem] font-medium first-letter:uppercase">{value}</dd>
            </div>
          ))}
        </dl>
        {awaiting > 0 && (
          <label className="ml-auto flex cursor-pointer items-center gap-2 text-[0.8125rem] text-muted-foreground select-none">
            <input
              type="checkbox"
              checked={onlyAwaiting}
              onChange={(e) => setOnlyAwaiting(e.target.checked)}
              className="size-4 rounded accent-[var(--agent)]"
            />
            Only findings awaiting a decision
          </label>
        )}
      </div>

      {run.status === "failed" && (
        <Notice tone="warn" title="The review couldn't load its data">
          Error {run.error_code}. Nothing was analysed or proposed.
        </Notice>
      )}
      {run.status === "completed" && run.reasoning_status !== "complete" && (
        <Notice tone="warn">
          {run.reasoning_status === "unavailable"
            ? "The AI analysis was unavailable for every risk in this review, so no actions were proposed."
            : "The AI analysis failed for some risks; no actions were proposed for those."}{" "}
          The risk register is unaffected - it doesn&apos;t depend on the model.
        </Notice>
      )}

      {shown.map((finding) => (
        <FindingCard
          key={finding.risk.risk_key}
          finding={finding}
          actions={finding.proposed_action_ids.map((id) => actionsById.get(id)).filter((a): a is RiskAction => !!a)}
          canDecide={canDecide}
        />
      ))}

      {notSelected > 0 && !onlyAwaiting && (
        <p className="text-center text-xs text-muted-foreground">
          {notSelected} lower-ranked {notSelected === 1 ? "risk was" : "risks were"} not sent to the model in this
          review. They&apos;re in the risk register.
        </p>
      )}
    </div>
  );
}

function FindingCard({ finding, actions, canDecide }: { finding: Finding; actions: RiskAction[]; canDecide: boolean }) {
  return (
    <article className="panel overflow-hidden">
      <header className="space-y-2 border-b border-hairline px-4 py-3.5 sm:px-5">
        <RiskHeadline risk={finding.risk} rank={finding.rank} />
        {/* Runs stored before the field existed come back with [] (risk_models.Risk default). */}
        <DataQualityNote issues={finding.risk.data_quality_issues} className="pl-9" />
      </header>

      <div className="space-y-4 px-4 py-4 sm:px-5">
        {finding.analysis ? (
          <div className="grid grid-cols-1 gap-x-8 gap-y-4 @3xl:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
            <div>
              <p className="flex items-center gap-2 text-xs font-medium text-agent-ink">
                <AgentMark size="sm" className="size-5 rounded-[5px]" /> AI analysis · root cause
              </p>
              <p className="mt-2 text-sm leading-relaxed text-pretty">{finding.analysis.root_cause}</p>
              {finding.analysis.evidence.length > 0 && (
                <>
                  <p className="mt-3 text-[0.6875rem] text-muted-foreground">Evidence the agent cited</p>
                  <ul className="mt-1 space-y-1">
                    {finding.analysis.evidence.map((item) => (
                      <li key={item} className="flex gap-2 text-[0.8125rem] leading-relaxed text-muted-foreground">
                        <span aria-hidden="true" className="mt-2 size-1 shrink-0 rounded-full bg-muted-foreground/60" />
                        {item}
                      </li>
                    ))}
                  </ul>
                </>
              )}
            </div>
            {finding.evidence_check && <EvidenceCheckNote check={finding.evidence_check} />}
          </div>
        ) : (
          <Notice tone={finding.analysis_status === "failed" ? "warn" : "info"} title={finding.analysis_status === "skipped" ? "Skipped" : "Not analysed"}>
            {finding.analysis_error}
          </Notice>
        )}

        {finding.analysis && actions.length === 0 && (
          <p className="text-xs text-muted-foreground">
            No new action proposed - either none passed validation or an equivalent action is already open.
          </p>
        )}
        {actions.length > 0 && (
          <div className="space-y-2.5">
            <p className="text-[0.6875rem] text-muted-foreground">
              {actions.length === 1 ? "Proposed action" : `${actions.length} proposed actions`}
            </p>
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
    <div className="rounded-lg border border-hairline bg-sunken/70 px-3.5 py-3 text-xs">
      <p className="text-[0.6875rem] text-muted-foreground">Checked by code against the records</p>
      <div className="mt-1.5 flex flex-wrap items-center gap-2">
        <EvidenceBadge level={check.level} />
        <span className="text-muted-foreground">{check.reasons.join(" · ")}</span>
      </div>
      {check.flagged.length > 0 && (
        <div className="mt-3 border-t border-hairline pt-2.5">
          <p className="font-medium">Check before approving - not confirmed by the data:</p>
          <ul className="mt-1.5 space-y-1.5">
            {check.flagged.map((f, i) => (
              <li key={`${f.where}-${i}`} className="leading-relaxed">
                &ldquo;{f.text}&rdquo;{" "}
                <span className="text-muted-foreground">
                  ({f.where}: {STATUS_LABEL[f.status] ?? f.status})
                </span>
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
