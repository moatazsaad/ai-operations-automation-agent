// The agent's panel. On a wide screen it docks beside the page (the page
// narrows to make room, and both stay usable); on anything narrower it is a
// modal sheet over the page, with the page made inert behind it.
"use client";

import { useEffect, useRef } from "react";
import { AnimatePresence, motion } from "motion/react";
import { RotateCcw, X } from "lucide-react";
import { Button } from "@/components/ui/button";
import { useSession } from "@/hooks/use-session";
import { useAgent } from "./agent-context";
import { AgentConsole } from "./agent-console";
import { AgentMark } from "./agent-mark";

export function AgentPanel({ docked }: { docked: boolean }) {
  const { open, closeAgent, thread, clear, isPending } = useAgent();
  const { isOperator } = useSession();
  const panelRef = useRef<HTMLDivElement>(null);
  const returnFocus = useRef<HTMLElement | null>(null);

  // Remember what had focus when the panel opened, and give it back on close.
  useEffect(() => {
    if (open) {
      returnFocus.current = document.activeElement as HTMLElement | null;
      if (!docked) {
        requestAnimationFrame(() => panelRef.current?.querySelector<HTMLElement>("#agent-prompt")?.focus());
      }
    } else if (returnFocus.current?.isConnected) {
      returnFocus.current.focus({ preventScroll: true });
      returnFocus.current = null;
    }
  }, [open, docked]);

  // Escape closes the sheet. Docked, it only closes when focus is inside
  // the panel, so Escape elsewhere (a dialog, a search box) isn't stolen.
  useEffect(() => {
    if (!open) return;
    function onKey(event: KeyboardEvent) {
      if (event.key !== "Escape" || event.defaultPrevented) return;
      if (docked && !panelRef.current?.contains(document.activeElement)) return;
      closeAgent();
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, docked, closeAgent]);

  return (
    <AnimatePresence>
      {open && (
        <>
          {!docked && (
            <motion.div
              key="scrim"
              aria-hidden="true"
              className="fixed inset-0 z-40 bg-[oklch(0.2_0.02_265/28%)] backdrop-blur-[2px] dark:bg-black/50"
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              exit={{ opacity: 0 }}
              transition={{ duration: 0.18 }}
              onClick={closeAgent}
            />
          )}
          <motion.div
            key="panel"
            ref={panelRef}
            id="agent-panel"
            role={docked ? "complementary" : "dialog"}
            aria-modal={docked ? undefined : true}
            aria-labelledby="agent-panel-title"
            initial={{ x: 24, opacity: 0 }}
            animate={{ x: 0, opacity: 1 }}
            exit={{ x: 24, opacity: 0 }}
            transition={{ duration: 0.24, ease: [0.22, 1, 0.36, 1] }}
            className={`fixed inset-y-0 right-0 z-50 flex w-full flex-col bg-background sm:w-[440px] ${
              docked ? "border-l border-hairline" : "shadow-(--pop-shadow) sm:border-l sm:border-hairline"
            }`}
          >
            <div className="flex h-14 shrink-0 items-center gap-3 border-b border-hairline px-4">
              <AgentMark active={isPending} />
              <div className="min-w-0 flex-1">
                <h2 id="agent-panel-title" className="text-sm font-semibold tracking-[-0.01em]">
                  Operations agent
                </h2>
                <p className="truncate text-[0.6875rem] text-muted-foreground">
                  {isOperator ? "Full toolset" : "Read-only toolset"} · answers from live records
                </p>
              </div>
              {thread.length > 0 && (
                <Button variant="ghost" size="sm" onClick={clear} disabled={isPending} title="Clear the thread">
                  <RotateCcw /> New
                </Button>
              )}
              <Button variant="ghost" size="icon-sm" onClick={closeAgent} aria-label="Close the agent panel">
                <X />
              </Button>
            </div>
            <AgentConsole />
          </motion.div>
        </>
      )}
    </AnimatePresence>
  );
}
