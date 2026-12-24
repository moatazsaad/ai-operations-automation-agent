// The AI Operations Agent conversation: suggestions, the thread of
// exchanges and the composer. Each question goes to POST /run-agent
// (unchanged backend), where an LLM agent answers by calling MCP tools over
// the same service functions the dashboard uses.
"use client";

import { useEffect, useRef, useState } from "react";
import { AnimatePresence, motion } from "motion/react";
import { ArrowUp, Check, Copy, CornerDownLeft, RotateCw } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Kbd, Notice } from "@/components/ui/kit";
import { Markdown } from "@/lib/markdown";
import { useSession } from "@/hooks/use-session";
import { useAgent, type AgentExchange } from "./agent-context";
import { AgentMark } from "./agent-mark";
import { ReferencedRecords } from "./referenced-records";

export const SUGGESTED_QUESTIONS: string[] = [
  "Show me delayed purchase orders",
  "Show me top delayed suppliers by average days delayed",
  "Show me low stock items",
  "Give me reorder recommendations",
  "Generate weekly operations report",
];

// The report tool is a write tool, withheld from read-only sessions (they
// generate the report from the Reports view instead).
const READ_ONLY_SUGGESTIONS: string[] = [
  ...SUGGESTED_QUESTIONS.slice(0, -1),
  "Which suppliers account for the most procurement spend?",
];

export function useSuggestions(): string[] {
  const { isOperator } = useSession();
  return isOperator ? SUGGESTED_QUESTIONS : READ_ONLY_SUGGESTIONS;
}

export function AgentConsole() {
  const { thread, isPending, ask, retry, focusRequest } = useAgent();
  const suggestions = useSuggestions();
  const [draft, setDraft] = useState("");
  const scrollRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);

  // Bring the newest exchange into view inside the panel, aligned to its
  // question - a long answer is read from the top, so jumping to its last
  // line would hide the start of it.
  const lastId = thread.at(-1)?.id;
  const lastStatus = thread.at(-1)?.status;
  useEffect(() => {
    const container = scrollRef.current;
    const latest = container?.querySelector<HTMLElement>("ol > li:last-child");
    if (container && latest) {
      container.scrollTo({ top: latest.offsetTop - 12, behavior: "smooth" });
    }
  }, [lastId, lastStatus]);

  useEffect(() => {
    if (focusRequest > 0) inputRef.current?.focus();
  }, [focusRequest]);

  // Grow the composer with its content, up to six lines.
  useEffect(() => {
    const el = inputRef.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = `${Math.min(el.scrollHeight, 6 * 22 + 12)}px`;
  }, [draft]);

  function submit(prompt = draft) {
    if (!prompt.trim() || isPending) return;
    ask(prompt);
    setDraft("");
  }

  return (
    <div className="flex min-h-0 flex-1 flex-col">
      <div
        ref={scrollRef}
        className="scrollbar-thin relative min-h-0 flex-1 overflow-y-auto overscroll-contain px-5 py-5"
        aria-live="polite"
        aria-busy={isPending}
      >
        {thread.length === 0 ? (
          <EmptyThread suggestions={suggestions} onPick={(prompt) => submit(prompt)} disabled={isPending} />
        ) : (
          <ol className="space-y-7">
            <AnimatePresence initial={false}>
              {thread.map((exchange) => (
                <Exchange key={exchange.id} exchange={exchange} onRetry={() => retry(exchange.id)} canRetry={!isPending} />
              ))}
            </AnimatePresence>
          </ol>
        )}
      </div>

      <div className="border-t border-hairline bg-surface px-4 pt-3 pb-4">
        {thread.length > 0 && (
          <div className="scrollbar-none fade-x -mx-4 mb-2.5 flex gap-1.5 overflow-x-auto px-4" aria-label="Suggested questions">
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
        )}
        <form
          onSubmit={(event) => {
            event.preventDefault();
            submit();
          }}
          className="flex items-end gap-2 rounded-xl border border-input bg-surface p-1.5 pl-3 shadow-[0_1px_2px_oklch(0.2_0.02_265/5%)] transition-shadow focus-within:border-agent/60 focus-within:ring-3 focus-within:ring-agent/15"
        >
          <label htmlFor="agent-prompt" className="sr-only">
            Ask a procurement, inventory, supplier or reporting question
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
            placeholder="Ask about suppliers, delays, stock or spend"
            className="max-h-40 min-h-8 flex-1 resize-none bg-transparent py-1.5 text-[0.9375rem] leading-[22px] outline-none placeholder:text-muted-foreground focus-visible:outline-none"
          />
          <Button
            type="submit"
            variant="agent"
            size="icon-sm"
            disabled={isPending || !draft.trim()}
            aria-label="Ask the agent"
            className="rounded-lg"
          >
            <ArrowUp />
          </Button>
        </form>
        <p className="mt-2 flex flex-wrap items-center justify-between gap-x-3 gap-y-1 px-0.5 text-[0.6875rem] text-muted-foreground">
          <span className="inline-flex items-center gap-1">
            <Kbd>
              <CornerDownLeft className="size-2.5" aria-label="Enter" />
            </Kbd>
            to send
          </span>
          <span>Each question is answered on its own, without memory of earlier ones.</span>
        </p>
      </div>
    </div>
  );
}

function EmptyThread({
  suggestions,
  onPick,
  disabled,
}: {
  suggestions: string[];
  onPick: (prompt: string) => void;
  disabled: boolean;
}) {
  return (
    <div className="flex min-h-full flex-col justify-end pb-2">
      <p className="text-lg font-semibold tracking-[-0.015em]">What do you want to know?</p>
      <p className="mt-1.5 text-sm leading-relaxed text-muted-foreground text-pretty">
        The agent queries the same records as the dashboard through read-only tools and answers with the figures it finds.
      </p>
      <p className="eyebrow mt-6 mb-2 text-muted-foreground">Try</p>
      <ul className="divide-y divide-hairline overflow-hidden rounded-lg border border-hairline bg-surface">
        {suggestions.map((prompt, index) => (
          <motion.li
            key={prompt}
            initial={{ opacity: 0, y: 4 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ delay: 0.05 + index * 0.035, duration: 0.25 }}
          >
            <button
              type="button"
              onClick={() => onPick(prompt)}
              disabled={disabled}
              className="group flex w-full items-center gap-3 px-3.5 py-2.5 text-left text-sm transition-colors hover:bg-sunken disabled:opacity-45"
            >
              <span className="min-w-0 flex-1">{prompt}</span>
              <ArrowUp
                aria-hidden="true"
                className="size-3.5 rotate-45 text-muted-foreground opacity-0 transition-opacity group-hover:opacity-100 group-focus-visible:opacity-100"
              />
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
      initial={{ opacity: 0, y: 8 }}
      animate={{ opacity: 1, y: 0 }}
      exit={{ opacity: 0 }}
      transition={{ duration: 0.22, ease: [0.22, 1, 0.36, 1] }}
      className="space-y-3"
    >
      <div className="flex justify-end">
        <p className="max-w-[88%] rounded-2xl rounded-br-md border border-hairline bg-sunken px-3.5 py-2 text-sm">
          <span className="sr-only">You asked: </span>
          {exchange.prompt}
        </p>
      </div>

      <div className="flex gap-3">
        <AgentMark size="sm" active={exchange.status === "pending"} className="mt-0.5" />
        <div className="min-w-0 flex-1">
          <span className="sr-only">Agent: </span>
          {exchange.status === "pending" && <Thinking startedAt={exchange.startedAt} />}
          {exchange.status === "error" && (
            <Notice
              tone="error"
              title="The agent couldn't answer"
              action={
                <Button variant="outline" size="sm" onClick={onRetry} disabled={!canRetry}>
                  <RotateCw /> Retry
                </Button>
              }
            >
              {exchange.error}
            </Notice>
          )}
          {exchange.status === "done" && exchange.response !== undefined && (
            <>
              <Markdown source={exchange.response} />
              <ReferencedRecords text={exchange.response} />
              <AnswerMeta response={exchange.response} durationMs={exchange.durationMs} />
            </>
          )}
        </div>
      </div>
    </motion.li>
  );
}

function Thinking({ startedAt }: { startedAt: number }) {
  // Real elapsed time since the request went out - not a fake progress bar.
  const [now, setNow] = useState(startedAt);
  useEffect(() => {
    const id = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(id);
  }, []);
  const seconds = Math.max(0, Math.floor((now - startedAt) / 1000));

  return (
    <div className="space-y-3 pt-1" role="status">
      <p className="flex items-baseline gap-2 text-sm text-muted-foreground">
        Querying operational data through MCP tools…
        <span className="figure text-xs" aria-hidden="true">
          {seconds}s
        </span>
      </p>
      <div className="relative h-px w-full overflow-hidden bg-hairline" aria-hidden="true">
        <span className="animate-scan absolute inset-y-0 left-0 w-1/3 bg-gradient-to-r from-transparent via-agent to-transparent" />
      </div>
      <div className="space-y-2" aria-hidden="true">
        <div className="loading-block h-3 w-11/12 rounded" />
        <div className="loading-block h-3 w-4/5 rounded" />
        <div className="loading-block h-3 w-3/5 rounded" />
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
    <div className="mt-3 flex items-center gap-1 text-[0.6875rem] text-muted-foreground">
      {durationMs !== undefined && <span className="tabular mr-2">{(durationMs / 1000).toFixed(1)} s</span>}
      <button
        type="button"
        onClick={copy}
        className="inline-flex h-6 items-center gap-1 rounded-md px-1.5 transition-colors hover:bg-muted hover:text-foreground"
      >
        {copied ? <Check className="size-3" aria-hidden="true" /> : <Copy className="size-3" aria-hidden="true" />}
        <span aria-live="polite">{copied ? "Copied" : "Copy answer"}</span>
      </button>
    </div>
  );
}
