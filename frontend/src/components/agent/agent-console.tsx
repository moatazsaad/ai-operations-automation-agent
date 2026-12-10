// The AI Operations Agent console - the centre of the page. Each question
// goes to POST /run-agent (unchanged backend), where an LLM agent answers by
// calling MCP tools over the same service functions the dashboard uses.
"use client";

import { useEffect, useRef, useState } from "react";
import { AnimatePresence, motion } from "motion/react";
import {
  ArrowUp,
  Check,
  Clock3,
  Copy,
  FileText,
  Gauge,
  Package,
  RotateCcw,
  RotateCw,
  Sparkles,
  Truck,
} from "lucide-react";
import type { LucideIcon } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Markdown } from "@/lib/markdown";
import { useSession } from "@/hooks/use-session";
import { useAgent, type AgentExchange } from "./agent-context";

export const SUGGESTED_QUESTIONS: { prompt: string; icon: LucideIcon }[] = [
  { prompt: "Show me delayed purchase orders", icon: Truck },
  { prompt: "Show me top delayed suppliers by average days delayed", icon: Clock3 },
  { prompt: "Show me low stock items", icon: Package },
  { prompt: "Give me reorder recommendations", icon: RotateCw },
  { prompt: "Generate weekly operations report", icon: FileText },
];

// The report tool is a write tool, withheld from read-only sessions (they
// generate the report from the Reports section instead).
const READ_ONLY_SUGGESTIONS: { prompt: string; icon: LucideIcon }[] = [
  ...SUGGESTED_QUESTIONS.slice(0, -1),
  { prompt: "Which suppliers account for the most procurement spend?", icon: FileText },
];

export function AgentConsole() {
  const { thread, isPending, ask, retry, clear } = useAgent();
  const { isOperator } = useSession();
  const suggestions = isOperator ? SUGGESTED_QUESTIONS : READ_ONLY_SUGGESTIONS;
  const [draft, setDraft] = useState("");
  const scrollRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);

  // Bring the newest exchange into view inside the console (not the page),
  // aligned to its question - a long answer is read from the top, so
  // jumping to its last line would hide the start of it.
  const lastId = thread.at(-1)?.id;
  const lastStatus = thread.at(-1)?.status;
  useEffect(() => {
    const container = scrollRef.current;
    const latest = container?.querySelector<HTMLElement>("ol > li:last-child");
    if (container && latest) {
      container.scrollTo({ top: latest.offsetTop - 16, behavior: "smooth" });
    }
  }, [lastId, lastStatus]);

  // Grow the composer with its content, up to six lines.
  useEffect(() => {
    const el = inputRef.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = `${Math.min(el.scrollHeight, 6 * 24 + 16)}px`;
  }, [draft]);

  function submit(prompt = draft) {
    if (!prompt.trim() || isPending) return;
    ask(prompt);
    setDraft("");
  }

  return (
    <div className="relative flex h-[clamp(520px,72vh,640px)] flex-col overflow-hidden rounded-2xl border border-hairline bg-surface shadow-[0_1px_0_0_var(--hairline),0_24px_60px_-28px_oklch(0.2_0.05_262/0.35)] dark:shadow-[0_24px_60px_-28px_oklch(0_0_0/0.7)]">
      {/* Header */}
      <div className="flex items-center gap-3 border-b border-hairline px-4 py-3 sm:px-5">
        <AgentGlyph active={isPending} />
        <div className="min-w-0 flex-1">
          <p className="text-sm font-semibold tracking-tight">Operations Agent</p>
          <p className="eyebrow truncate !text-[0.625rem] text-muted-foreground">
            LLM · MCP tools · {isOperator ? "full toolset" : "read-only toolset"}
          </p>
        </div>
        {thread.length > 0 && (
          <Button variant="ghost" size="sm" onClick={clear} disabled={isPending} className="text-muted-foreground">
            <RotateCcw /> New thread
          </Button>
        )}
      </div>

      {/* Thread */}
      <div
        ref={scrollRef}
        // No overscroll-contain: with a short thread the wheel must still
        // scroll the page, or the console traps it.
        className="relative flex-1 overflow-y-auto px-4 py-5 sm:px-5"
        aria-live="polite"
        aria-busy={isPending}
      >
        {thread.length === 0 ? (
          <EmptyState suggestions={suggestions} onPick={(prompt) => submit(prompt)} disabled={isPending} />
        ) : (
          <ol className="space-y-6">
            <AnimatePresence initial={false}>
              {thread.map((exchange) => (
                <Exchange key={exchange.id} exchange={exchange} onRetry={() => retry(exchange.id)} canRetry={!isPending} />
              ))}
            </AnimatePresence>
          </ol>
        )}
      </div>

      {/* Composer */}
      <div className="border-t border-hairline bg-background/40 px-3 pt-2.5 pb-3 sm:px-4">
        {thread.length > 0 && (
          <div className="scrollbar-none -mx-1 mb-2 flex gap-1.5 overflow-x-auto px-1">
            {suggestions.map(({ prompt }) => (
              <button
                key={prompt}
                type="button"
                onClick={() => submit(prompt)}
                disabled={isPending}
                className="shrink-0 rounded-full border border-hairline bg-surface px-2.5 py-1 text-xs text-muted-foreground transition-colors hover:border-primary/40 hover:text-foreground disabled:opacity-50"
              >
                {prompt}
              </button>
            ))}
          </div>
        )}
        <form
          onSubmit={(event) => {
            event.preventDefault();
            submit();
          }}
          className="flex items-end gap-2 rounded-xl border border-input bg-surface p-1.5 pl-3 transition-shadow focus-within:border-primary/50 focus-within:ring-3 focus-within:ring-primary/15"
        >
          <label htmlFor="agent-prompt" className="sr-only">
            Ask a procurement, inventory, supplier, sales, or reporting question
          </label>
          <textarea
            id="agent-prompt"
            ref={inputRef}
            rows={1}
            value={draft}
            onChange={(e) => setDraft(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
                e.preventDefault();
                submit();
              }
            }}
            placeholder="Ask about suppliers, delays, stock or spend..."
            className="max-h-40 min-h-8 flex-1 resize-none bg-transparent py-1.5 text-[0.9375rem] leading-6 outline-none placeholder:text-muted-foreground/70"
          />
          <Button
            type="submit"
            size="icon"
            disabled={isPending || !draft.trim()}
            aria-label="Ask the agent"
            className="size-9 rounded-lg"
          >
            <ArrowUp className="size-4" />
          </Button>
        </form>
        <p className="mt-1.5 flex flex-wrap justify-between gap-x-3 px-1 text-[0.6875rem] text-muted-foreground">
          <span>Enter to send · Shift + Enter for a new line</span>
          <span>Each question is answered on its own - the agent keeps no memory between turns.</span>
        </p>
      </div>
    </div>
  );
}

function EmptyState({
  suggestions,
  onPick,
  disabled,
}: {
  suggestions: { prompt: string; icon: LucideIcon }[];
  onPick: (prompt: string) => void;
  disabled: boolean;
}) {
  return (
    <div className="flex min-h-full flex-col justify-center">
      <p className="font-display text-[1.75rem] leading-tight tracking-tight sm:text-[2rem]">
        What needs attention <span className="italic text-muted-foreground">today?</span>
      </p>
      <p className="mt-2 max-w-md text-sm text-muted-foreground">
        The agent answers from live operational data. It picks the tools it needs - delays, stock, suppliers, spend -
        and cites the figures it finds.
      </p>
      <ul className="mt-6 grid gap-2 sm:grid-cols-2">
        {suggestions.map(({ prompt, icon: Icon }, index) => (
          <motion.li
            key={prompt}
            initial={{ opacity: 0, y: 6 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ delay: 0.15 + index * 0.05, duration: 0.3 }}
            className={index === suggestions.length - 1 ? "sm:col-span-2" : ""}
          >
            <button
              type="button"
              onClick={() => onPick(prompt)}
              disabled={disabled}
              className="group flex w-full items-center gap-3 rounded-xl border border-hairline bg-background/50 px-3 py-2.5 text-left text-sm transition-all hover:border-primary/40 hover:bg-accent/60 disabled:opacity-50"
            >
              <span className="flex size-7 shrink-0 items-center justify-center rounded-lg bg-muted text-muted-foreground transition-colors group-hover:bg-primary group-hover:text-primary-foreground">
                <Icon className="size-3.5" />
              </span>
              <span className="min-w-0 flex-1">{prompt}</span>
              <ArrowUp className="size-3.5 rotate-45 text-muted-foreground opacity-0 transition-opacity group-hover:opacity-100" />
            </button>
          </motion.li>
        ))}
      </ul>
    </div>
  );
}

function Exchange({
  exchange,
  onRetry,
  canRetry,
}: {
  exchange: AgentExchange;
  onRetry: () => void;
  canRetry: boolean;
}) {
  return (
    <motion.li
      layout="position"
      initial={{ opacity: 0, y: 10 }}
      animate={{ opacity: 1, y: 0 }}
      exit={{ opacity: 0 }}
      transition={{ duration: 0.25, ease: "easeOut" }}
      className="space-y-3"
    >
      <div className="flex justify-end">
        <p className="max-w-[85%] rounded-2xl rounded-br-md bg-foreground px-3.5 py-2 text-sm text-background">
          {exchange.prompt}
        </p>
      </div>

      <div className="flex gap-3">
        <AgentGlyph small active={exchange.status === "pending"} />
        <div className="min-w-0 flex-1 pt-0.5">
          {exchange.status === "pending" && <Thinking />}
          {exchange.status === "error" && (
            <div className="rounded-lg border border-destructive/30 bg-destructive/8 px-3 py-2.5 text-sm">
              <p className="font-medium text-destructive">The agent could not answer.</p>
              <p className="mt-0.5 text-muted-foreground">{exchange.error}</p>
              <Button variant="outline" size="sm" className="mt-2" onClick={onRetry} disabled={!canRetry}>
                <RotateCw /> Try again
              </Button>
            </div>
          )}
          {exchange.status === "done" && exchange.response !== undefined && (
            <>
              <Markdown source={exchange.response} />
              <AnswerMeta response={exchange.response} durationMs={exchange.durationMs} />
            </>
          )}
        </div>
      </div>
    </motion.li>
  );
}

function Thinking() {
  return (
    <div className="space-y-2.5" role="status">
      <p className="flex items-center gap-2 text-sm text-muted-foreground">
        <Gauge className="size-3.5 text-primary" />
        Querying operational data through MCP tools
        <span className="inline-flex gap-0.5" aria-hidden="true">
          {[0, 1, 2].map((i) => (
            <motion.span
              key={i}
              className="size-1 rounded-full bg-muted-foreground"
              animate={{ opacity: [0.2, 1, 0.2] }}
              transition={{ duration: 1.2, repeat: Infinity, delay: i * 0.2 }}
            />
          ))}
        </span>
      </p>
      <div className="relative h-px w-full overflow-hidden bg-hairline">
        <span className="animate-scan absolute inset-y-0 left-0 w-1/3 bg-gradient-to-r from-transparent via-primary to-transparent [animation:scan_1.6s_ease-in-out_infinite]" />
      </div>
      <div className="space-y-2 pt-1">
        <div className="loading-block h-3 w-11/12 rounded" />
        <div className="loading-block h-3 w-4/5 rounded" />
        <div className="loading-block h-3 w-2/3 rounded" />
      </div>
    </div>
  );
}

function AnswerMeta({ response, durationMs }: { response: string; durationMs?: number }) {
  const [copied, setCopied] = useState(false);

  async function copy() {
    try {
      await navigator.clipboard.writeText(response);
      setCopied(true);
      setTimeout(() => setCopied(false), 1500);
    } catch {
      // Clipboard can be unavailable (permissions, insecure context); the
      // text is on screen to select by hand, so there is nothing to report.
    }
  }

  return (
    <div className="mt-3 flex items-center gap-3 text-[0.6875rem] text-muted-foreground">
      {durationMs !== undefined && <span className="figure">Answered in {(durationMs / 1000).toFixed(1)} s</span>}
      <button
        type="button"
        onClick={copy}
        className="inline-flex items-center gap-1 rounded px-1 py-0.5 transition-colors hover:bg-muted hover:text-foreground"
      >
        {copied ? <Check className="size-3" /> : <Copy className="size-3" />}
        {copied ? "Copied" : "Copy"}
      </button>
    </div>
  );
}

export function AgentGlyph({ small = false, active = false }: { small?: boolean; active?: boolean }) {
  return (
    <span
      aria-hidden="true"
      className={`relative flex shrink-0 items-center justify-center rounded-lg bg-primary text-primary-foreground ${
        small ? "size-7" : "size-9"
      }`}
    >
      <Sparkles className={small ? "size-3.5" : "size-4"} />
      {active && (
        <motion.span
          className="absolute inset-0 rounded-lg ring-2 ring-primary"
          animate={{ opacity: [0.6, 0], scale: [1, 1.35] }}
          transition={{ duration: 1.4, repeat: Infinity, ease: "easeOut" }}
        />
      )}
    </span>
  );
}
