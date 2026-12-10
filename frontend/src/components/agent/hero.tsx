// First screen: what the platform is, how it works, and the agent to try it
// on. The pipeline on the left is the real architecture (chapter 0), and
// every number in it is a live count from the same API as the dashboard.
"use client";

import { motion } from "motion/react";
import { Database, ListOrdered, ShieldCheck, Sparkles } from "lucide-react";
import type { LucideIcon } from "lucide-react";
import { AgentConsole } from "./agent-console";
import { DATA_MODE, DATA_MODE_LABEL } from "@/lib/data-mode";
import { pluralize } from "@/lib/format";
import { useRiskRegister, useRiskReview, useRiskReviews } from "@/hooks/use-risk-review";
import type { DelayedPurchaseOrder, SupplierPerformance } from "@/lib/types";

interface HeroProps {
  supplierPerformance: SupplierPerformance[];
  delayedPurchaseOrders: DelayedPurchaseOrder[];
  metricsLoading: boolean;
}

export function Hero({ supplierPerformance, delayedPurchaseOrders, metricsLoading }: HeroProps) {
  const register = useRiskRegister();
  const reviews = useRiskReviews();
  const latestId = reviews.data?.[0]?.id ?? null;
  const latest = useRiskReview(latestId);

  const critical = register.data?.filter((r) => r.severity === "critical").length ?? 0;
  const awaiting = latest.data?.actions.filter((a) => a.status === "proposed").length ?? 0;
  // Settled = we know there is no review to describe (none yet, or the
  // read failed); show the fixed description instead of a loading bar.
  const reviewsSettled = (reviews.isSuccess && latestId === null) || reviews.isError || latest.isError;

  const steps: Step[] = [
    {
      icon: Database,
      title: "Live operational data",
      body: "Suppliers, inventory and purchase orders in PostgreSQL.",
      stat: metricsLoading
        ? null
        : `${pluralize(supplierPerformance.length, "supplier")} · ${pluralize(delayedPurchaseOrders.length, "delayed PO")}`,
    },
    {
      icon: ListOrdered,
      title: "Rules rank the risk",
      body: "Fixed, auditable rules detect and prioritise risk - not the model.",
      stat: register.data
        ? `${pluralize(register.data.length, "risk")} · ${critical} critical`
        : register.isError
          ? "Register unavailable"
          : null,
    },
    {
      icon: Sparkles,
      title: "The agent investigates",
      body: "An LLM answers questions and analyses top risks through MCP tools.",
      stat: latest.data
        ? `Review #${latest.data.id} · ${pluralize(latest.data.llm_calls, "model call")}`
        : reviewsSettled
          ? "Reviews run on demand"
          : null,
    },
    {
      icon: ShieldCheck,
      title: "A human approves",
      body: "Proposed actions are validated, then wait for an operator. All of it is audited.",
      stat: latest.data
        ? awaiting > 0
          ? `${pluralize(awaiting, "action")} awaiting approval`
          : "Nothing awaiting approval"
        : reviewsSettled
          ? "Approval gate on every action"
          : null,
    },
  ];

  return (
    <section id="agent" aria-labelledby="hero-title" className="relative">
      <div aria-hidden="true" className="dot-grid pointer-events-none absolute inset-x-0 -top-10 h-[560px]" />
      {/* Three blocks: intro, console, pipeline. On a phone they stack in
          that order, so the agent is the second thing you see; on desktop
          the console spans both rows on the right. */}
      <div className="grid grid-cols-1 gap-x-12 gap-y-10 pt-8 pb-4 lg:grid-cols-[minmax(0,5fr)_minmax(0,7fr)] lg:gap-y-8 lg:pt-14">
        <div className="flex flex-col lg:col-start-1 lg:row-start-1">
          <motion.p
            initial={{ opacity: 0, y: 6 }}
            animate={{ opacity: 1, y: 0 }}
            className="eyebrow flex items-center gap-2 text-muted-foreground"
          >
            <span className="relative flex size-2">
              <span className="absolute inline-flex size-full animate-ping rounded-full bg-positive opacity-60 motion-reduce:animate-none" />
              <span className="relative inline-flex size-2 rounded-full bg-positive" />
            </span>
            AI Procurement Control Tower
          </motion.p>
          <motion.h1
            id="hero-title"
            initial={{ opacity: 0, y: 10 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ delay: 0.05, duration: 0.5 }}
            className="mt-4 font-display text-[2.6rem] leading-[1.02] tracking-[-0.02em] text-balance sm:text-[3.4rem] xl:text-[3.9rem]"
          >
            Procurement risk, found by rules, <span className="italic text-primary">investigated by AI</span>,
            approved by people.
          </motion.h1>
          <motion.p
            initial={{ opacity: 0, y: 10 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ delay: 0.12, duration: 0.5 }}
            className="mt-5 max-w-xl text-base leading-relaxed text-muted-foreground text-pretty"
          >
            One control tower for supplier delays, stock-outs and spend. Ask the operations agent anything - it
            answers from the same live data as every chart below.
          </motion.p>
        </div>

        <motion.div
          initial={{ opacity: 0, y: 16 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ delay: 0.15, duration: 0.6, ease: [0.22, 1, 0.36, 1] }}
          className="lg:sticky lg:top-24 lg:col-start-2 lg:row-span-2 lg:row-start-1 lg:self-start"
        >
          <AgentConsole />
        </motion.div>

        <div className="lg:col-start-1 lg:row-start-2">
          <p className="eyebrow mb-4 text-muted-foreground">How it works</p>
          <ol>
            {steps.map((step, index) => (
              <PipelineStep key={step.title} step={step} index={index} last={index === steps.length - 1} />
            ))}
          </ol>

          <p className="mt-2 text-xs text-muted-foreground">
            <span className="font-medium text-foreground/80">{DATA_MODE_LABEL[DATA_MODE].short}.</span>{" "}
            {DATA_MODE_LABEL[DATA_MODE].long}
          </p>
        </div>
      </div>
    </section>
  );
}

interface Step {
  icon: LucideIcon;
  title: string;
  body: string;
  stat: string | null;
}

function PipelineStep({ step, index, last }: { step: Step; index: number; last: boolean }) {
  const Icon = step.icon;
  return (
    <motion.li
      initial={{ opacity: 0, x: -8 }}
      animate={{ opacity: 1, x: 0 }}
      transition={{ delay: 0.2 + index * 0.08, duration: 0.4 }}
      className="relative flex gap-4 pb-5"
    >
      {!last && (
        <span aria-hidden="true" className="absolute top-9 bottom-0 left-[15px] w-px overflow-hidden bg-hairline">
          <motion.span
            className="absolute inset-x-0 top-0 h-1/2 bg-gradient-to-b from-primary/0 via-primary/70 to-primary/0"
            animate={{ y: ["-100%", "200%"] }}
            transition={{ duration: 2.4, repeat: Infinity, delay: index * 0.6, ease: "easeInOut" }}
          />
        </span>
      )}
      <span className="relative z-10 flex size-8 shrink-0 items-center justify-center rounded-lg border border-hairline bg-surface text-foreground">
        <Icon className="size-3.5" />
      </span>
      <div className="min-w-0 pt-0.5">
        <p className="flex flex-wrap items-baseline gap-x-2 text-sm font-semibold tracking-tight">
          <span className="figure text-[0.6875rem] font-normal text-muted-foreground">0{index + 1}</span>
          {step.title}
        </p>
        <p className="mt-0.5 text-sm text-muted-foreground">{step.body}</p>
        <p className="figure mt-1.5 min-h-4 text-xs text-primary">
          {step.stat ?? <span className="loading-block inline-block h-3 w-40 rounded align-middle" />}
        </p>
      </div>
    </motion.li>
  );
}
