// The command menu (Cmd/Ctrl+K): one box for going anywhere, doing
// anything the session may do, finding a risk by item, supplier or PO, and -
// for whatever isn't a command - asking the agent. Every entry runs a real
// action; nothing here is decorative.
"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { Dialog as DialogPrimitive } from "@base-ui/react/dialog";
import { useTheme } from "next-themes";
import { ArrowRight, CornerDownLeft, LogOut, Monitor, Moon, Search, SearchCheck, Sun } from "lucide-react";
import type { LucideIcon } from "lucide-react";
import { AgentMark } from "@/components/agent/agent-mark";
import { useAgent } from "@/components/agent/agent-context";
import { useSuggestions } from "@/components/agent/agent-console";
import { SEVERITY_DOT } from "@/components/risk/risk-badges";
import { Kbd } from "@/components/ui/kit";
import { NAV_ITEMS } from "./nav-items";
import { useView } from "@/hooks/use-view";
import { setWantsOperatorSignIn, useLogout, useSession } from "@/hooks/use-session";
import { useReviewRunning, useRiskRegister, useStartRiskReview } from "@/hooks/use-risk-review";
import { cn } from "@/lib/utils";

export const COMMAND_MENU_EVENT = "aiops:command-menu";

/** Opens the command menu from anywhere (buttons dispatch this). */
export function openCommandMenu() {
  window.dispatchEvent(new Event(COMMAND_MENU_EVENT));
}

interface Item {
  id: string;
  group: string;
  label: string;
  hint?: string;
  keywords?: string;
  icon: LucideIcon | "agent" | { dot: string };
  run: () => void;
}

export function CommandMenu() {
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const [active, setActive] = useState(0);
  const listRef = useRef<HTMLDivElement>(null);

  const { navigate } = useView();
  const { ask, openAgent, isPending } = useAgent();
  const { isOperator, isGuest } = useSession();
  const { setTheme } = useTheme();
  const { mutate: logout } = useLogout();
  const register = useRiskRegister();
  const start = useStartRiskReview();
  const running = useReviewRunning();
  const suggestions = useSuggestions();

  useEffect(() => {
    function onKey(event: KeyboardEvent) {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        setOpen((o) => !o);
      }
    }
    const onOpen = () => setOpen(true);
    window.addEventListener("keydown", onKey);
    window.addEventListener(COMMAND_MENU_EVENT, onOpen);
    return () => {
      window.removeEventListener("keydown", onKey);
      window.removeEventListener(COMMAND_MENU_EVENT, onOpen);
    };
  }, []);

  const q = query.trim().toLowerCase();

  const items = useMemo<Item[]>(() => {
    const close = (fn: () => void) => () => {
      setOpen(false);
      fn();
    };
    const all: Item[] = [];

    if (q) {
      all.push({
        id: "ask",
        group: "Agent",
        label: `Ask the agent: "${query.trim()}"`,
        icon: "agent",
        run: close(() => ask(query, { reveal: true })),
      });
    }

    for (const nav of NAV_ITEMS) {
      all.push({
        id: `go-${nav.id}`,
        group: "Go to",
        label: nav.label,
        keywords: `view page open ${nav.id}`,
        icon: nav.icon,
        run: close(() => navigate(nav.id)),
      });
    }

    all.push({
      id: "open-agent",
      group: "Actions",
      label: "Open the agent",
      hint: "/",
      keywords: "chat ai question assistant",
      icon: "agent",
      run: close(() => openAgent({ focus: true })),
    });
    if (isOperator && !running) {
      all.push({
        id: "run-review",
        group: "Actions",
        label: "Run an AI risk review",
        keywords: "investigate analyse start agent",
        icon: SearchCheck,
        run: close(() => {
          start.mutate();
          navigate("risks", { riskTab: "review" });
        }),
      });
    }
    all.push(
      { id: "audit", group: "Actions", label: "Open the audit trail", keywords: "history log decisions", icon: ArrowRight, run: close(() => navigate("risks", { riskTab: "audit" })) },
      { id: "report", group: "Actions", label: "Generate the weekly report", keywords: "pdf export executive", icon: ArrowRight, run: close(() => navigate("reports")) },
      { id: "theme-light", group: "Theme", label: "Light theme", keywords: "appearance mode", icon: Sun, run: close(() => setTheme("light")) },
      { id: "theme-dark", group: "Theme", label: "Dark theme", keywords: "appearance mode night", icon: Moon, run: close(() => setTheme("dark")) },
      { id: "theme-system", group: "Theme", label: "Match system theme", keywords: "appearance mode auto", icon: Monitor, run: close(() => setTheme("system")) },
      {
        id: "sign-out",
        group: "Session",
        label: isGuest ? "Operator sign in" : "Sign out",
        keywords: "log out login account",
        icon: LogOut,
        run: close(() => {
          if (isGuest) setWantsOperatorSignIn(true);
          logout();
        }),
      }
    );

    let filtered = q
      ? all.filter((item) => item.id === "ask" || `${item.label} ${item.keywords ?? ""} ${item.group}`.toLowerCase().includes(q))
      : all;

    // Risks: found by title, supplier or PO once the query says something.
    if (q.length >= 2 && register.data) {
      const poId = q.replace(/^po\s*/, "").replace(/^#/, "");
      const matches = register.data
        .map((risk, index) => ({ risk, rank: index + 1 }))
        .filter(
          ({ risk }) =>
            risk.title.toLowerCase().includes(q) ||
            risk.supplier_names.some((s) => s.toLowerCase().includes(q)) ||
            risk.purchase_order_ids.some((id) => String(id) === poId)
        )
        .slice(0, 6);
      filtered = [
        ...filtered,
        ...matches.map(({ risk, rank }) => ({
          id: `risk-${risk.risk_key}`,
          group: "Risks",
          label: risk.title,
          hint: `#${rank}`,
          icon: { dot: SEVERITY_DOT[risk.severity] },
          run: close(() => navigate("risks", { riskTab: "register", riskKey: risk.risk_key })),
        })),
      ];
    }

    if (!q) {
      filtered = [
        ...suggestions.slice(0, 3).map((prompt) => ({
          id: `suggest-${prompt}`,
          group: "Ask the agent",
          label: prompt,
          icon: "agent" as const,
          run: close(() => ask(prompt, { reveal: true })),
        })),
        ...filtered,
      ];
    }
    return filtered;
  }, [q, query, ask, navigate, openAgent, isOperator, isGuest, running, start, setTheme, logout, register.data, suggestions]);

  // eslint-disable-next-line react-hooks/set-state-in-effect -- the highlight resets when the list changes
  useEffect(() => setActive(0), [q]);

  useEffect(() => {
    listRef.current?.querySelector<HTMLElement>(`[data-index="${active}"]`)?.scrollIntoView({ block: "nearest" });
  }, [active]);

  function onKeyDown(event: React.KeyboardEvent) {
    if (event.key === "ArrowDown") {
      event.preventDefault();
      setActive((a) => (items.length ? (a + 1) % items.length : 0));
    } else if (event.key === "ArrowUp") {
      event.preventDefault();
      setActive((a) => (items.length ? (a - 1 + items.length) % items.length : 0));
    } else if (event.key === "Enter" && !event.nativeEvent.isComposing) {
      event.preventDefault();
      const item = items[active];
      if (item && !(item.icon === "agent" && isPending && item.id !== "open-agent")) item.run();
    }
  }

  let lastGroup = "";

  return (
    <DialogPrimitive.Root
      open={open}
      onOpenChange={(next) => {
        setOpen(next);
        if (!next) setQuery("");
      }}
    >
      <DialogPrimitive.Portal>
        <DialogPrimitive.Backdrop className="fixed inset-0 z-[60] bg-[oklch(0.2_0.02_265/25%)] backdrop-blur-[2px] duration-150 data-open:animate-in data-open:fade-in-0 data-closed:animate-out data-closed:fade-out-0 dark:bg-black/55" />
        <DialogPrimitive.Popup
          aria-label="Command menu"
          className="fixed top-[12vh] left-1/2 z-[60] flex max-h-[min(560px,76vh)] w-[min(620px,calc(100vw-1.5rem))] -translate-x-1/2 flex-col overflow-hidden rounded-xl border border-hairline bg-popover text-popover-foreground shadow-(--pop-shadow) outline-none duration-150 data-open:animate-in data-open:fade-in-0 data-open:zoom-in-[0.98] data-closed:animate-out data-closed:fade-out-0 data-closed:zoom-out-[0.98]"
        >
          <DialogPrimitive.Title className="sr-only">Command menu</DialogPrimitive.Title>
          <div className="flex items-center gap-3 border-b border-hairline px-4">
            <Search aria-hidden="true" className="size-4 shrink-0 text-muted-foreground" />
            <input
              autoFocus
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              onKeyDown={onKeyDown}
              placeholder="Search, jump to a risk, or ask the agent"
              role="combobox"
              aria-expanded="true"
              aria-controls="command-list"
              aria-activedescendant={items[active] ? `command-${active}` : undefined}
              aria-autocomplete="list"
              className="h-13 min-w-0 flex-1 bg-transparent text-[0.9375rem] outline-none placeholder:text-muted-foreground focus-visible:outline-none"
            />
            <Kbd>esc</Kbd>
          </div>

          <div ref={listRef} id="command-list" role="listbox" aria-label="Commands" className="scrollbar-thin flex-1 overflow-y-auto p-1.5">
            {items.length === 0 && <p className="px-3 py-8 text-center text-sm text-muted-foreground">Nothing matches.</p>}
            {items.map((item, index) => {
              const header = item.group !== lastGroup ? item.group : null;
              lastGroup = item.group;
              const selected = index === active;
              return (
                <div key={item.id}>
                  {header && (
                    <p role="presentation" className="px-2.5 pt-2.5 pb-1 text-[0.6875rem] font-medium text-muted-foreground">
                      {header}
                    </p>
                  )}
                  <div
                    id={`command-${index}`}
                    data-index={index}
                    role="option"
                    aria-selected={selected}
                    onMouseMove={() => setActive(index)}
                    onClick={() => item.run()}
                    className={cn(
                      "flex h-9 cursor-pointer items-center gap-3 rounded-md px-2.5 text-sm",
                      selected ? "bg-muted text-foreground" : "text-foreground/90"
                    )}
                  >
                    <ItemIcon icon={item.icon} />
                    <span className="min-w-0 flex-1 truncate">{item.label}</span>
                    {item.hint && <span className="figure shrink-0 text-xs text-muted-foreground">{item.hint}</span>}
                    {selected && <CornerDownLeft aria-hidden="true" className="size-3.5 shrink-0 text-muted-foreground" />}
                  </div>
                </div>
              );
            })}
          </div>

          <div className="flex items-center gap-4 border-t border-hairline bg-sunken/60 px-4 py-2 text-[0.6875rem] text-muted-foreground">
            <span className="flex items-center gap-1.5">
              <Kbd>↑</Kbd>
              <Kbd>↓</Kbd> move
            </span>
            <span className="flex items-center gap-1.5">
              <Kbd>↵</Kbd> select
            </span>
            <span className="ml-auto hidden sm:block">Anything that isn&apos;t a command goes to the agent</span>
          </div>
        </DialogPrimitive.Popup>
      </DialogPrimitive.Portal>
    </DialogPrimitive.Root>
  );
}

function ItemIcon({ icon }: { icon: Item["icon"] }) {
  if (icon === "agent") return <AgentMark size="sm" className="size-5 rounded-[5px]" />;
  if (typeof icon === "object" && "dot" in icon) {
    return (
      <span className="flex size-5 shrink-0 items-center justify-center" aria-hidden="true">
        <span className={cn("size-2 rounded-full", icon.dot)} />
      </span>
    );
  }
  const Icon = icon;
  return (
    <span className="flex size-5 shrink-0 items-center justify-center text-muted-foreground" aria-hidden="true">
      <Icon className="size-4" />
    </span>
  );
}
