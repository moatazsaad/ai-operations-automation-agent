// The panels that only the Today view uses: how the system works (with live
// counts), the decision callout, the ask bar and the top of the register.
"use client";

import { useEffect, useState } from "react";
import { ArrowRight, ArrowUpRight, Database, ListOrdered, ShieldCheck, X } from "lucide-react";
import type { LucideIcon } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Kbd, Panel, Skeleton, Notice } from "@/components/ui/kit";
import { AgentMark } from "@/components/agent/agent-mark";
import { useAgent } from "@/components/agent/agent-context";
import { useSuggestions } from "@/components/agent/agent-console";
import { RiskMeta } from "@/components/risk/risk-register-list";
import { SEVERITY_RAIL, SeverityBadge } from "@/components/risk/risk-badges";
import { useView } from "@/hooks/use-view";
import { useSession } from "@/hooks/use-session";
import { useLatestReview, useReviewRunning, useRiskRegister } from "@/hooks/use-risk-review";
import { pluralize } from "@/lib/format";
import { cn } from "@/lib/utils";

const DISMISSED_KEY = "aiops:how-it-works-dismissed";

/** First-visit explainer: the four stages, each with a live figure. */
export function HowItWorks({ suppliers, delayedPos }: { suppliers: number | null; delayedPos: number | null }) {
  const [dismissed, setDismissed] = useState(true);
  const register = useRiskRegister();
  const { latest, reviews } = useLatestReview();

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- reads localStorage once, after mount
    setDismissed(window.localStorage.getItem(DISMISSED_KEY) === "1");
  }, []);

  if (dismissed) return null;

  const critical = register.data?.filter((r) => r.severity === "critical").length ?? 0;
  const awaiting = latest.data?.actions.filter((a) => a.status === "proposed").length ?? 0;
  const noReview = reviews.isError || (reviews.isSuccess && reviews.data.length === 0);

  const steps: { icon: LucideIcon | "agent"; title: string; body: string; stat: string | null }[] = [
    {
      icon: Database,
      title: "Live records",
      body: "Suppliers, stock and purchase orders in PostgreSQL.",
      stat: suppliers === null ? null : `${pluralize(suppliers, "supplier")} · ${pluralize(delayedPos ?? 0, "delayed PO")}`,
    },
    {
      icon: ListOrdered,
      title: "Rules rank the risk",
      body: "Fixed, auditable rules - not the model - decide what matters.",
      stat: register.data ? `${pluralize(register.data.length, "risk")} · ${critical} critical` : register.isError ? "Register unavailable" : null,
    },
    {
      icon: "agent",
      title: "The agent investigates",
      body: "An LLM answers questions and analyses top risks through read-only MCP tools.",
      stat: latest.data ? `Review #${latest.data.id} · ${pluralize(latest.data.llm_calls, "model call")}` : noReview ? "Reviews run on demand" : null,
    },
    {
      icon: ShieldCheck,
      title: "A person approves",
      body: "Proposals are validated, then wait for an operator. Everything is audited.",
      stat: latest.data ? (awaiting > 0 ? `${pluralize(awaiting, "action")} awaiting approval` : "Nothing awaiting approval") : noReview ? "Approval gate on every action" : null,
    },
  ];

  return (
    <section aria-labelledby="how-title" className="panel relative mb-6 overflow-hidden">
      <div className="flex items-center justify-between gap-4 px-5 pt-4">
        <h2 id="how-title" className="eyebrow text-muted-foreground">
          How this works
        </h2>
        <Button
          variant="ghost"
          size="icon-xs"
          aria-label="Dismiss the explainer"
          title="Dismiss"
          onClick={() => {
            window.localStorage.setItem(DISMISSED_KEY, "1");
            setDismissed(true);
          }}
        >
          <X />
        </Button>
      </div>
      <ol className="grid grid-cols-1 gap-px @2xl:grid-cols-2 @5xl:grid-cols-4">
        {steps.map((step, index) => (
          <li key={step.title} className="relative flex gap-3 px-5 pt-3 pb-5">
            <span className="flex size-8 shrink-0 items-center justify-center">
              {step.icon === "agent" ? (
                <AgentMark />
              ) : (
                <span className="flex size-8 items-center justify-center rounded-[7px] border border-hairline bg-sunken">
                  <step.icon className="size-4" aria-hidden="true" />
                </span>
              )}
            </span>
            <div className="min-w-0">
              <p className="text-sm font-medium">
                <span className="figure mr-1.5 text-xs text-muted-foreground">0{index + 1}</span>
                {step.title}
              </p>
              <p className="mt-0.5 text-[0.8125rem] leading-snug text-muted-foreground text-pretty">{step.body}</p>
              <p className="tabular mt-2 min-h-4 text-xs font-medium">
                {step.stat ?? <Skeleton className="inline-block h-3 w-36 align-middle" />}
              </p>
            </div>
          </li>
        ))}
      </ol>
    </section>
  );
}

/** Shown when the latest review has proposals waiting, or one is running. */
export function DecisionCallout() {
  const { navigate } = useView();
  const { isOperator } = useSession();
  const { latest } = useLatestReview();
  const running = useReviewRunning();
  const waiting = latest.data?.actions.filter((a) => a.status === "proposed") ?? [];

  if (running) {
    return (
      <div className="mb-6 flex flex-wrap items-center gap-3 rounded-xl border border-agent/30 bg-agent/[0.05] px-4 py-3" role="status">
        <AgentMark size="sm" active />
        <p className="min-w-0 flex-1 text-sm">The agent is investigating the top-ranked risks.</p>
        <Button variant="outline" size="sm" onClick={() => navigate("risks", { riskTab: "review" })}>
          Watch it in Risks <ArrowRight />
        </Button>
      </div>
    );
  }
  if (!latest.data || waiting.length === 0) return null;

  return (
    <section
      aria-labelledby="decisions-title"
      className="mb-6 overflow-hidden rounded-xl border border-agent/30 bg-surface shadow-[0_0_0_4px_color-mix(in_oklch,var(--agent)_6%,transparent)]"
    >
      <div className="flex flex-wrap items-center gap-x-4 gap-y-3 px-4 py-3.5 sm:px-5">
        <span className="tabular flex size-8 items-center justify-center rounded-full bg-agent text-sm font-semibold text-agent-foreground">
          {waiting.length}
        </span>
        <div className="min-w-0 flex-1 basis-56">
          <h2 id="decisions-title" className="text-sm font-semibold">
            {waiting.length === 1 ? "1 proposed action is" : `${waiting.length} proposed actions are`} waiting for{" "}
            {isOperator ? "your decision" : "an operator"}
          </h2>
          <p className="mt-0.5 truncate text-[0.8125rem] text-muted-foreground">
            From review #{latest.data.id}: {waiting.map((a) => a.title).join(" · ")}
          </p>
        </div>
        <Button size="sm" className="max-sm:w-full" onClick={() => navigate("risks", { riskTab: "review" })}>
          {isOperator ? "Review and decide" : "View proposals"} <ArrowRight />
        </Button>
      </div>
    </section>
  );
}

/** The agent, one keystroke away: a single-line composer with suggestions. */
export function AskBar() {
  const { ask, isPending } = useAgent();
  const suggestions = useSuggestions().slice(0, 4);
  const [draft, setDraft] = useState("");

  function submit(prompt: string) {
    if (!prompt.trim() || isPending) return;
    ask(prompt, { reveal: true });
    setDraft("");
  }

  return (
    <section aria-label="Ask the operations agent">
      <form
        onSubmit={(e) => {
          e.preventDefault();
          submit(draft);
        }}
        className="panel flex items-center gap-3 py-2 pr-2 pl-3 transition-shadow focus-within:border-agent/50 focus-within:ring-3 focus-within:ring-agent/12"
      >
        <AgentMark />
        <label htmlFor="ask-bar" className="sr-only">
          Ask the operations agent
        </label>
        <input
          id="ask-bar"
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          placeholder="Ask the agent about suppliers, delays, stock or spend"
          autoComplete="off"
          className="h-9 min-w-0 flex-1 bg-transparent text-[0.9375rem] outline-none placeholder:text-muted-foreground focus-visible:outline-none"
        />
        <span className="hidden items-center gap-1 text-xs text-muted-foreground @2xl:flex" aria-hidden="true">
          or press <Kbd>/</Kbd>
        </span>
        <Button type="submit" variant="agent" size="sm" disabled={isPending || !draft.trim()}>
          Ask
        </Button>
      </form>
      <div className="scrollbar-none fade-x mt-2 flex gap-1.5 overflow-x-auto pb-0.5" aria-label="Suggested questions">
        {suggestions.map((prompt) => (
          <button
            key={prompt}
            type="button"
            onClick={() => submit(prompt)}
            disabled={isPending}
            className="shrink-0 rounded-full border border-border bg-surface px-2.5 py-1 text-xs text-muted-foreground transition-colors hover:border-agent/40 hover:text-foreground disabled:opacity-45"
          >
            {prompt}
          </button>
        ))}
      </div>
    </section>
  );
}

/** The first rows of the register, each a way into the Risks view. */
export function TopRisks({ count = 6 }: { count?: number }) {
  const { navigate } = useView();
  const register = useRiskRegister();
  const risks = register.data ?? [];

  return (
    <Panel
      id="top-risks"
      title="Top risks"
      description="The highest-ranked rows of the risk register."
      actions={
        risks.length > 0 && (
          <Button variant="ghost" size="sm" onClick={() => navigate("risks", { riskTab: "register" })}>
            All {risks.length} <ArrowRight />
          </Button>
        )
      }
    >
      {register.isLoading ? (
        <div className="space-y-4 border-t border-hairline px-5 py-4" role="status" aria-label="Loading risks">
          {Array.from({ length: count }, (_, i) => (
            <div key={i} className="space-y-2">
              <Skeleton className="h-4 w-20" />
              <Skeleton className="h-4" style={{ width: `${90 - i * 7}%` }} />
            </div>
          ))}
        </div>
      ) : register.isError ? (
        <div className="border-t border-hairline p-4">
          <Notice tone="error" title="Couldn't load the risk register" />
        </div>
      ) : risks.length === 0 ? (
        <p className="border-t border-hairline px-5 py-8 text-center text-sm text-muted-foreground">
          No procurement risks detected.
        </p>
      ) : (
        <ol className="divide-y divide-hairline border-t border-hairline">
          {risks.slice(0, count).map((risk, index) => (
            <li
              key={risk.risk_key}
              className={cn("relative before:absolute before:inset-y-0 before:left-0 before:w-[3px]", SEVERITY_RAIL[risk.severity])}
            >
              <button
                type="button"
                onClick={() => navigate("risks", { riskTab: "register", riskKey: risk.risk_key })}
                className="group flex w-full items-start gap-3 py-3 pr-4 pl-5 text-left transition-colors hover:bg-sunken focus-visible:-outline-offset-2"
              >
                <span className="figure w-5 shrink-0 pt-0.5 text-xs text-muted-foreground">{String(index + 1).padStart(2, "0")}</span>
                <span className="min-w-0 flex-1">
                  <SeverityBadge severity={risk.severity} />
                  <span className="mt-1.5 block text-sm leading-snug font-medium text-pretty">{risk.title}</span>
                  <RiskMeta risk={risk} className="mt-1" />
                </span>
                <ArrowUpRight
                  aria-hidden="true"
                  className="mt-0.5 size-4 shrink-0 text-muted-foreground opacity-0 transition-opacity group-hover:opacity-100 group-focus-visible:opacity-100"
                />
              </button>
            </li>
          ))}
        </ol>
      )}
    </Panel>
  );
}
