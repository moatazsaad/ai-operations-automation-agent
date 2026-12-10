// The rule-derived briefing and recommended actions. Both are labelled as
// rules, not AI (chapter 12 §7): every line comes from an if-statement over
// the fetched metrics. Each briefing line can hand its question to the
// agent, which is where the AI actually comes in.
"use client";

import { useState } from "react";
import { AnimatePresence, motion } from "motion/react";
import { ArrowUpRight, ChevronDown, ClipboardList, PackagePlus, PhoneCall, ScanSearch } from "lucide-react";
import type { LucideIcon } from "lucide-react";
import { useAgent } from "@/components/agent/agent-context";
import type { ActionGroup, ActionKind, BriefingItem } from "@/lib/derive-dashboard-text";

export function Briefing({ insights, actions }: { insights: BriefingItem[]; actions: ActionGroup[] }) {
  return (
    <div className="grid grid-cols-1 items-start gap-6 lg:grid-cols-[minmax(0,7fr)_minmax(0,5fr)]">
      <BriefingList insights={insights} />
      <RecommendedActions groups={actions} />
    </div>
  );
}

function BriefingList({ insights }: { insights: BriefingItem[] }) {
  const { ask, isPending } = useAgent();

  return (
    <div className="rounded-2xl border border-hairline bg-surface">
      <div className="flex items-baseline justify-between gap-4 border-b border-hairline px-5 py-4">
        <h3 className="text-sm font-semibold tracking-tight">Briefing</h3>
        <p className="eyebrow !text-[0.625rem] text-muted-foreground">Rule-derived · hand off to the agent</p>
      </div>
      <ol>
        {insights.map((insight, index) => (
          <motion.li
            key={insight.text}
            initial={{ opacity: 0, y: 6 }}
            whileInView={{ opacity: 1, y: 0 }}
            viewport={{ once: true }}
            transition={{ delay: index * 0.05 }}
            className="group flex items-start gap-4 border-b border-hairline px-5 py-4 transition-colors last:border-b-0 hover:bg-muted/30"
          >
            <span className="figure w-5 shrink-0 pt-1 text-xs text-muted-foreground">{String(index + 1).padStart(2, "0")}</span>
            <p className="min-w-0 flex-1 text-[0.9375rem] leading-relaxed text-pretty">
              {insight.tone === "risk" && (
                <span aria-label="Risk" className="mr-2 inline-block size-1.5 -translate-y-0.5 rounded-full bg-sev-critical" />
              )}
              {insight.text}
            </p>
            <button
              type="button"
              onClick={() => ask(insight.prompt, { reveal: true })}
              disabled={isPending}
              title={`Ask the agent: "${insight.prompt}"`}
              aria-label={`Ask the agent: ${insight.prompt}`}
              className="inline-flex shrink-0 items-center gap-1 rounded-full border border-hairline px-2.5 py-1 text-xs font-medium text-muted-foreground transition-all group-hover:border-primary/40 group-hover:text-primary hover:bg-primary hover:!text-primary-foreground disabled:opacity-40"
            >
              Ask <ArrowUpRight className="size-3" />
            </button>
          </motion.li>
        ))}
      </ol>
    </div>
  );
}

const GROUP_META: Record<ActionKind, { icon: LucideIcon; title: (n: number) => string }> = {
  reorder: { icon: PackagePlus, title: (n) => `Reorder ${n} item${n === 1 ? "" : "s"}` },
  safety_stock: { icon: ClipboardList, title: (n) => `Record safety stock for ${n} item${n === 1 ? "" : "s"}` },
  follow_up: { icon: PhoneCall, title: (n) => `Chase ${n} delayed PO${n === 1 ? "" : "s"}` },
  supplier_review: { icon: ScanSearch, title: () => "Review supplier performance" },
};

function RecommendedActions({ groups }: { groups: ActionGroup[] }) {
  const total = groups.reduce((s, g) => s + g.items.length, 0);

  return (
    <div className="rounded-2xl border border-hairline bg-surface">
      <div className="flex items-baseline justify-between gap-4 border-b border-hairline px-5 py-4">
        <h3 className="text-sm font-semibold tracking-tight">Recommended actions</h3>
        <p className="figure text-xs text-muted-foreground">{total} total</p>
      </div>
      {groups.length === 0 ? (
        <p className="px-5 py-8 text-center text-sm text-muted-foreground">No urgent action required.</p>
      ) : (
        <ul>
          {groups.map((group) => (
            <ActionGroupRow key={group.kind} group={group} />
          ))}
        </ul>
      )}
    </div>
  );
}

function ActionGroupRow({ group }: { group: ActionGroup }) {
  const [open, setOpen] = useState(false);
  const meta = GROUP_META[group.kind];
  const Icon = meta.icon;
  const panelId = `actions-${group.kind}`;

  return (
    <li className="border-b border-hairline last:border-b-0">
      <button
        type="button"
        onClick={() => setOpen((o) => !o)}
        aria-expanded={open}
        aria-controls={panelId}
        className="flex w-full items-start gap-3 px-5 py-4 text-left transition-colors hover:bg-muted/40"
      >
        <span className="flex size-8 shrink-0 items-center justify-center rounded-lg bg-muted text-foreground">
          <Icon className="size-4" />
        </span>
        <span className="min-w-0 flex-1">
          <span className="block text-sm font-medium">{meta.title(group.items.length)}</span>
          <span className="mt-0.5 block truncate text-xs text-muted-foreground">{group.items[0]}</span>
        </span>
        <span className="figure rounded-md bg-muted px-1.5 py-0.5 text-xs">{group.items.length}</span>
        <ChevronDown className={`mt-1 size-4 shrink-0 text-muted-foreground transition-transform ${open ? "rotate-180" : ""}`} />
      </button>
      <AnimatePresence initial={false}>
        {open && (
          <motion.div
            id={panelId}
            initial={{ height: 0, opacity: 0 }}
            animate={{ height: "auto", opacity: 1 }}
            exit={{ height: 0, opacity: 0 }}
            transition={{ duration: 0.25, ease: [0.22, 1, 0.36, 1] }}
            className="overflow-hidden"
          >
            <ul className="max-h-72 space-y-1 overflow-y-auto px-5 pb-4 pl-16">
              {group.items.map((item) => (
                <li key={item} className="flex gap-2 text-[0.8125rem] leading-relaxed text-muted-foreground">
                  <span aria-hidden="true" className="mt-2 size-1 shrink-0 rounded-full bg-muted-foreground/50" />
                  {item}
                </li>
              ))}
            </ul>
          </motion.div>
        )}
      </AnimatePresence>
    </li>
  );
}
