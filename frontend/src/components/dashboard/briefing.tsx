// The rule-derived briefing and recommended actions. Both are labelled as
// rules, not AI (chapter 12 §7): every line comes from an if-statement over
// the fetched metrics. Each briefing line can hand its question to the
// agent, which is where the AI actually comes in.
"use client";

import { useState } from "react";
import { AnimatePresence, motion } from "motion/react";
import { ChevronDown, ClipboardList, PackagePlus, PhoneCall, ScanSearch } from "lucide-react";
import type { LucideIcon } from "lucide-react";
import { Panel, EmptyState } from "@/components/ui/kit";
import { AgentMark } from "@/components/agent/agent-mark";
import { useAgent } from "@/components/agent/agent-context";
import type { ActionGroup, ActionKind, BriefingItem } from "@/lib/derive-dashboard-text";
import { cn } from "@/lib/utils";

export function BriefingList({ insights }: { insights: BriefingItem[] }) {
  const { ask, isPending } = useAgent();

  return (
    <Panel id="briefing" title="Briefing" description="Derived by rules from the figures above. Hand any line to the agent.">
      <ol className="divide-y divide-hairline border-t border-hairline">
        {insights.map((insight) => (
          <li key={insight.text} className="group flex items-start gap-3 px-5 py-3.5">
            <span
              aria-hidden="true"
              className={cn(
                "mt-[7px] size-1.5 shrink-0 rounded-full",
                insight.tone === "risk" ? "bg-sev-critical" : "bg-sev-low"
              )}
            />
            <p className="min-w-0 flex-1 text-sm leading-relaxed text-pretty">
              {insight.tone === "risk" && <span className="sr-only">Risk: </span>}
              {insight.text}
            </p>
            <button
              type="button"
              onClick={() => ask(insight.prompt, { reveal: true })}
              disabled={isPending}
              title={`Ask the agent: "${insight.prompt}"`}
              aria-label={`Ask the agent: ${insight.prompt}`}
              className="-my-0.5 inline-flex h-7 shrink-0 items-center gap-1.5 rounded-md border border-transparent pr-2 pl-1 text-xs font-medium text-muted-foreground transition-colors group-hover:border-border hover:border-agent/40 hover:text-foreground disabled:opacity-45"
            >
              <AgentMark size="sm" className="size-5 rounded-[5px]" />
              Ask
            </button>
          </li>
        ))}
      </ol>
    </Panel>
  );
}

const GROUP_META: Record<ActionKind, { icon: LucideIcon; title: (n: number) => string }> = {
  reorder: { icon: PackagePlus, title: (n) => `Reorder ${n} item${n === 1 ? "" : "s"}` },
  safety_stock: { icon: ClipboardList, title: (n) => `Record safety stock for ${n} item${n === 1 ? "" : "s"}` },
  follow_up: { icon: PhoneCall, title: (n) => `Chase ${n} delayed PO${n === 1 ? "" : "s"}` },
  supplier_review: { icon: ScanSearch, title: () => "Review supplier performance" },
};

export function RecommendedActions({ groups }: { groups: ActionGroup[] }) {
  const total = groups.reduce((s, g) => s + g.items.length, 0);

  return (
    <Panel
      id="recommended-actions"
      title="Recommended actions"
      description="Rule-derived to-dos, grouped by kind."
      actions={<span className="tabular text-xs text-muted-foreground">{total} total</span>}
    >
      {groups.length === 0 ? (
        <EmptyState title="No urgent action required" className="border-t border-hairline py-8" />
      ) : (
        <ul className="divide-y divide-hairline border-t border-hairline">
          {groups.map((group) => (
            <ActionGroupRow key={group.kind} group={group} />
          ))}
        </ul>
      )}
    </Panel>
  );
}

function ActionGroupRow({ group }: { group: ActionGroup }) {
  const [open, setOpen] = useState(false);
  const meta = GROUP_META[group.kind];
  const Icon = meta.icon;
  const panelId = `actions-${group.kind}`;

  return (
    <li>
      <button
        type="button"
        onClick={() => setOpen((o) => !o)}
        aria-expanded={open}
        aria-controls={panelId}
        className="flex w-full items-center gap-3 px-5 py-3 text-left transition-colors hover:bg-sunken focus-visible:-outline-offset-2"
      >
        <span className="flex size-8 shrink-0 items-center justify-center rounded-lg border border-hairline bg-sunken text-foreground">
          <Icon className="size-4" aria-hidden="true" />
        </span>
        <span className="min-w-0 flex-1">
          <span className="block text-sm font-medium">{meta.title(group.items.length)}</span>
          <span className="mt-0.5 block truncate text-xs text-muted-foreground">{group.items[0]}</span>
        </span>
        <ChevronDown
          aria-hidden="true"
          className={cn("size-4 shrink-0 text-muted-foreground transition-transform duration-200", open && "rotate-180")}
        />
      </button>
      <AnimatePresence initial={false}>
        {open && (
          <motion.div
            id={panelId}
            initial={{ height: 0, opacity: 0 }}
            animate={{ height: "auto", opacity: 1 }}
            exit={{ height: 0, opacity: 0 }}
            transition={{ duration: 0.22, ease: [0.22, 1, 0.36, 1] }}
            className="overflow-hidden"
          >
            <ul className="scrollbar-thin max-h-72 space-y-1.5 overflow-y-auto pr-5 pb-4 pl-16">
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
