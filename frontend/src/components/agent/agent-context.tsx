// Conversation state for the AI Operations Agent, shared so any section can
// hand the agent a question ("Ask the agent" on a briefing line) and the
// console shows it.
//
// The backend is single-turn: POST /run-agent answers each prompt on its own
// and keeps no history. The thread is a client-side log of those
// independent exchanges, and the console says so - it never sends earlier
// turns back as if the agent remembered them.
"use client";

import { createContext, useCallback, useContext, useMemo, useRef, useState } from "react";
import { useAskAgent } from "@/hooks/use-metrics";

export interface AgentExchange {
  id: number;
  prompt: string;
  status: "pending" | "done" | "error";
  response?: string;
  error?: string;
  startedAt: number;
  durationMs?: number;
}

interface AgentContextValue {
  thread: AgentExchange[];
  isPending: boolean;
  ask: (prompt: string, options?: { reveal?: boolean }) => void;
  retry: (id: number) => void;
  clear: () => void;
}

const AgentContext = createContext<AgentContextValue | null>(null);

export function AgentProvider({ children }: { children: React.ReactNode }) {
  const [thread, setThread] = useState<AgentExchange[]>([]);
  const nextId = useRef(1);
  const { mutateAsync, isPending } = useAskAgent();

  const run = useCallback(
    async (id: number, prompt: string) => {
      const startedAt = performance.now();
      try {
        const result = await mutateAsync(prompt);
        setThread((t) =>
          t.map((x) =>
            x.id === id
              ? { ...x, status: "done", response: result.response, durationMs: performance.now() - startedAt }
              : x
          )
        );
      } catch (error) {
        setThread((t) =>
          t.map((x) =>
            x.id === id
              ? {
                  ...x,
                  status: "error",
                  error: error instanceof Error ? error.message : "The agent could not be reached.",
                  durationMs: performance.now() - startedAt,
                }
              : x
          )
        );
      }
    },
    [mutateAsync]
  );

  const ask = useCallback(
    (raw: string, options?: { reveal?: boolean }) => {
      const prompt = raw.trim();
      // One question at a time: the endpoint is rate limited, and a second
      // answer arriving mid-read is harder to follow than a short wait.
      if (!prompt || isPending) return;
      const id = nextId.current++;
      setThread((t) => [...t, { id, prompt, status: "pending", startedAt: Date.now() }]);
      if (options?.reveal) {
        document.getElementById("agent")?.scrollIntoView({ behavior: "smooth", block: "start" });
      }
      void run(id, prompt);
    },
    [isPending, run]
  );

  const retry = useCallback(
    (id: number) => {
      if (isPending) return;
      const exchange = thread.find((x) => x.id === id);
      if (!exchange) return;
      setThread((t) =>
        t.map((x) => (x.id === id ? { ...x, status: "pending", error: undefined, startedAt: Date.now() } : x))
      );
      void run(id, exchange.prompt);
    },
    [isPending, run, thread]
  );

  const clear = useCallback(() => {
    if (!isPending) setThread([]);
  }, [isPending]);

  const value = useMemo(() => ({ thread, isPending, ask, retry, clear }), [thread, isPending, ask, retry, clear]);
  return <AgentContext.Provider value={value}>{children}</AgentContext.Provider>;
}

export function useAgent(): AgentContextValue {
  const value = useContext(AgentContext);
  if (!value) throw new Error("useAgent must be used inside <AgentProvider>");
  return value;
}
