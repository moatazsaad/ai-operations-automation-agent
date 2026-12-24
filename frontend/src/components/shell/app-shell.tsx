// The frame around every view: a sidebar on desktop, a two-row top bar on
// smaller screens, the agent panel, and the "/" shortcut that opens the
// agent from anywhere (Cmd/Ctrl+K belongs to the command menu).
"use client";

import { useEffect, useState } from "react";
import { Loader2, Search } from "lucide-react";
import { LogoMark } from "@/components/brand/logo-mark";
import { SessionBar, SessionCard } from "@/components/auth/session-bar";
import { ThemeSwitch, ThemeToggle } from "@/components/theme-toggle";
import { AgentPanel } from "@/components/agent/agent-panel";
import { AgentMark } from "@/components/agent/agent-mark";
import { useAgent } from "@/components/agent/agent-context";
import { Kbd } from "@/components/ui/kit";
import { useView, type ViewId } from "@/hooks/use-view";
import { AGENT_DOCK_QUERY, useMediaQuery } from "@/hooks/use-media-query";
import { useLatestReview, useReviewRunning } from "@/hooks/use-risk-review";
import { DATA_MODE, DATA_MODE_LABEL } from "@/lib/data-mode";
import { cn } from "@/lib/utils";
import { NAV_ITEMS } from "./nav-items";
import { openCommandMenu } from "./command-menu";

function isTypingTarget(target: EventTarget | null): boolean {
  if (!(target instanceof HTMLElement)) return false;
  return target.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(target.tagName);
}

function useShortcutLabel(): string {
  const [label, setLabel] = useState("Ctrl K");
  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- reads the platform once, after mount
    if (/Mac|iPhone|iPad/.test(navigator.userAgent)) setLabel("⌘K");
  }, []);
  return label;
}

export function AppShell({ children }: { children: React.ReactNode }) {
  const { open, openAgent } = useAgent();
  const docked = useMediaQuery(AGENT_DOCK_QUERY);
  const overlay = open && !docked;

  useEffect(() => {
    function onKey(event: KeyboardEvent) {
      if (event.key === "/" && !event.metaKey && !event.ctrlKey && !event.altKey && !isTypingTarget(event.target)) {
        if (document.querySelector('[role="dialog"][data-open]')) return;
        event.preventDefault();
        openAgent({ focus: true });
      }
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [openAgent]);

  // Links from the previous layout pointed at #agent; open the panel for them.
  useEffect(() => {
    if (window.location.hash === "#agent") openAgent();
  }, [openAgent]);

  return (
    <>
      <a
        href="#main"
        className="sr-only focus:not-sr-only focus:fixed focus:top-3 focus:left-3 focus:z-[60] focus:rounded-md focus:bg-foreground focus:px-3 focus:py-2 focus:text-sm focus:text-background"
      >
        Skip to content
      </a>
      <div
        // While the agent sheet covers the page, the page can't be reached by
        // Tab or a screen reader - the sheet behaves as a modal dialog.
        inert={overlay}
        className="min-h-dvh lg:grid lg:grid-cols-[232px_minmax(0,1fr)]"
      >
        <Sidebar />
        <div
          className={cn(
            "flex min-h-dvh min-w-0 flex-col transition-[padding] duration-200 ease-out",
            open && docked && "pr-[440px]"
          )}
        >
          <MobileBar />
          <main id="main" tabIndex={-1} className="@container flex-1 px-4 pt-6 pb-16 outline-none sm:px-8 lg:px-10 lg:pt-9">
            <div className="mx-auto w-full max-w-[1200px]">{children}</div>
          </main>
          <footer className="border-t border-hairline px-4 py-5 sm:px-8 lg:px-10">
            <div className="mx-auto flex max-w-[1200px] flex-wrap items-center justify-between gap-2 text-xs text-muted-foreground">
              <p>{DATA_MODE_LABEL[DATA_MODE].long}</p>
              <p className="figure">FastAPI · PostgreSQL · MCP · Next.js</p>
            </div>
          </footer>
        </div>
      </div>
      <AgentPanel docked={docked} />
    </>
  );
}

function useNavBadges(): Partial<Record<ViewId, React.ReactNode>> {
  const { latest } = useLatestReview();
  const running = useReviewRunning();
  const awaiting = latest.data?.actions.filter((a) => a.status === "proposed").length ?? 0;
  if (running) {
    return {
      risks: (
        <span className="flex items-center gap-1 text-[0.6875rem] text-agent-ink">
          <Loader2 className="size-3 animate-spin" aria-hidden="true" />
          <span className="sr-only">Review running</span>
        </span>
      ),
    };
  }
  if (awaiting > 0) {
    return {
      risks: (
        <span
          className="tabular inline-flex h-[18px] min-w-[18px] items-center justify-center rounded-full bg-agent px-1.5 text-[0.6875rem] font-semibold text-agent-foreground"
          title={`${awaiting} awaiting approval`}
        >
          {awaiting}
          <span className="sr-only"> awaiting approval</span>
        </span>
      ),
    };
  }
  return {};
}

function CommandButton() {
  const shortcut = useShortcutLabel();
  return (
    <button
      type="button"
      onClick={openCommandMenu}
      className="flex h-8 w-full items-center gap-2.5 rounded-md px-2 text-left text-[0.8125rem] font-medium text-muted-foreground transition-colors hover:bg-foreground/[0.04] hover:text-foreground"
    >
      <Search className="size-4" aria-hidden="true" />
      <span className="flex-1">Search</span>
      <Kbd>{shortcut}</Kbd>
    </button>
  );
}

function AskButton({ className }: { className?: string }) {
  const { openAgent, open } = useAgent();
  return (
    <button
      type="button"
      onClick={() => openAgent({ focus: true })}
      aria-expanded={open}
      aria-controls="agent-panel"
      className={cn(
        "group flex h-9 w-full items-center gap-2.5 rounded-lg border border-border bg-surface pr-1.5 pl-1.5 text-left text-[0.8125rem] text-muted-foreground shadow-[0_1px_1px_oklch(0.2_0.02_265/4%)] transition-colors hover:border-agent/40 hover:text-foreground",
        className
      )}
    >
      <AgentMark size="sm" />
      <span className="flex-1">Ask the agent</span>
      <Kbd>/</Kbd>
    </button>
  );
}

function Sidebar() {
  const { view } = useView();
  const badges = useNavBadges();

  return (
    <aside className="sticky top-0 hidden h-dvh flex-col border-r border-hairline bg-sunken lg:flex" aria-label="Main">
      <a href="#today" className="mx-3 mt-3 flex items-center gap-2.5 rounded-lg px-2 py-2" title="Go to Today">
        <LogoMark className="size-7" />
        <span className="leading-none">
          <span className="block text-[0.8125rem] font-semibold tracking-[-0.01em]">Control Tower</span>
          <span className="mt-1 block text-[0.6875rem] text-muted-foreground">AI procurement</span>
        </span>
      </a>

      <div className="px-3 pt-3 pb-2">
        <AskButton />
      </div>

      <nav aria-label="Views" className="px-3 pt-1">
        <div className="mb-1">
          <CommandButton />
        </div>
        <ul className="space-y-0.5 border-t border-hairline pt-2">
          {NAV_ITEMS.map(({ id, label, icon: Icon }) => {
            const active = view === id;
            return (
              <li key={id}>
                <a
                  href={`#${id}`}
                  aria-current={active ? "page" : undefined}
                  className={cn(
                    "flex h-8 items-center gap-2.5 rounded-md px-2 text-[0.8125rem] font-medium transition-colors",
                    active
                      ? "bg-surface text-foreground shadow-[0_1px_2px_oklch(0.2_0.02_265/8%),0_0_0_1px_var(--hairline)]"
                      : "text-muted-foreground hover:bg-foreground/[0.04] hover:text-foreground"
                  )}
                >
                  <Icon className={cn("size-4", active ? "text-foreground" : "text-muted-foreground")} aria-hidden="true" />
                  <span className="flex-1">{label}</span>
                  {badges[id]}
                </a>
              </li>
            );
          })}
        </ul>
      </nav>

      <div className="mt-auto space-y-3 border-t border-hairline p-3">
        <div className="flex items-center justify-between gap-2 px-1">
          <DataModeTag />
          <ThemeSwitch />
        </div>
        <div className="rounded-lg px-1 pt-1">
          <SessionCard />
        </div>
      </div>
    </aside>
  );
}

function MobileBar() {
  const { view } = useView();
  const { openAgent, open } = useAgent();
  const badges = useNavBadges();

  return (
    <header className="sticky top-0 z-30 border-b border-hairline bg-background/85 backdrop-blur-xl supports-[backdrop-filter]:bg-background/70 lg:hidden">
      <div className="flex h-13 items-center gap-2 px-4 sm:px-8">
        <a href="#today" className="flex items-center gap-2" aria-label="Control Tower - Today">
          <LogoMark className="size-7" />
          <span className="text-[0.8125rem] font-semibold tracking-[-0.01em] max-[359px]:sr-only">Control Tower</span>
        </a>
        <div className="ml-auto flex items-center gap-1">
          <button
            type="button"
            onClick={openCommandMenu}
            aria-label="Search and commands"
            className="flex size-8 items-center justify-center rounded-md text-muted-foreground hover:bg-muted hover:text-foreground"
          >
            <Search className="size-4" aria-hidden="true" />
          </button>
          <button
            type="button"
            onClick={() => openAgent({ focus: true })}
            aria-expanded={open}
            aria-controls="agent-panel"
            className="flex h-8 items-center gap-2 rounded-lg border border-border bg-surface pr-2.5 pl-1 text-[0.8125rem] font-medium"
          >
            <AgentMark size="sm" />
            Ask
          </button>
          <ThemeToggle />
          <SessionBar />
        </div>
      </div>
      <nav aria-label="Views" className="scrollbar-none overflow-x-auto max-sm:fade-x">
        <ul className="flex w-max gap-1 px-3 pb-2 sm:px-7">
          {NAV_ITEMS.map(({ id, label, icon: Icon }) => {
            const active = view === id;
            return (
              <li key={id}>
                <a
                  href={`#${id}`}
                  aria-current={active ? "page" : undefined}
                  className={cn(
                    "flex h-8 items-center gap-1.5 rounded-md px-2.5 text-[0.8125rem] font-medium transition-colors",
                    active ? "bg-foreground text-background" : "text-muted-foreground hover:bg-muted hover:text-foreground"
                  )}
                >
                  <Icon className="size-3.5" aria-hidden="true" />
                  {label}
                  {badges[id]}
                </a>
              </li>
            );
          })}
        </ul>
      </nav>
    </header>
  );
}

export function DataModeTag() {
  const label = DATA_MODE_LABEL[DATA_MODE];
  const isDemo = DATA_MODE === "demo";
  return (
    <span title={label.long} className="inline-flex items-center gap-1.5 text-[0.6875rem] font-medium text-muted-foreground">
      <span aria-hidden="true" className={cn("size-1.5 rounded-full", isDemo ? "bg-sev-medium" : "bg-positive")} />
      {label.short}
    </span>
  );
}
