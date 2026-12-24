// Which view the dashboard shows, kept in the URL hash (#risks, #analytics...).
//
// A hash, not routes: the app is a static export served by Nginx, and
// /reports/ is already an API path there, so real routes would collide.
// The hash also keeps links from the previous single-page layout working
// (#overview, #risk, #agent...), and the browser's back button moves
// between views for free.
"use client";

import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from "react";

export type ViewId = "today" | "risks" | "analytics" | "data" | "reports";
export type RiskTab = "register" | "review" | "audit";

export const VIEW_IDS: readonly ViewId[] = ["today", "risks", "analytics", "data", "reports"];

// Anchors from the old one-page layout, mapped to where that content lives now.
const ALIASES: Record<string, ViewId> = {
  overview: "today",
  agent: "today",
  risk: "risks",
};

export function viewFromHash(hash: string): ViewId {
  const key = hash.replace(/^#/, "").split("/")[0];
  if ((VIEW_IDS as readonly string[]).includes(key)) return key as ViewId;
  return ALIASES[key] ?? "today";
}

interface NavigateOptions {
  /** Open the Risks view on this tab. */
  riskTab?: RiskTab;
  /** Expand and scroll to this risk in the register. */
  riskKey?: string;
}

interface ViewContextValue {
  view: ViewId;
  navigate: (view: ViewId, options?: NavigateOptions) => void;
  /** A one-shot request from navigate(), consumed by the Risks view. */
  riskIntent: NavigateOptions | null;
  clearRiskIntent: () => void;
}

const ViewContext = createContext<ViewContextValue | null>(null);

export function ViewProvider({ children }: { children: React.ReactNode }) {
  // The provider only mounts in the browser (after the session check), so
  // the hash can be read on the first render - no flash of the wrong view.
  const [view, setView] = useState<ViewId>(() =>
    typeof window === "undefined" ? "today" : viewFromHash(window.location.hash)
  );
  const [riskIntent, setRiskIntent] = useState<NavigateOptions | null>(null);
  const firstRun = useRef(true);

  useEffect(() => {
    const sync = () => setView(viewFromHash(window.location.hash));
    sync();
    window.addEventListener("hashchange", sync);
    return () => window.removeEventListener("hashchange", sync);
  }, []);

  // Each view starts at the top, and focus moves to its heading so a screen
  // reader announces the new view (a hash change alone announces nothing).
  useEffect(() => {
    if (firstRun.current) {
      firstRun.current = false;
      return;
    }
    window.scrollTo({ top: 0 });
    requestAnimationFrame(() => document.getElementById("view-title")?.focus({ preventScroll: true }));
  }, [view]);

  const navigate = useCallback((next: ViewId, options?: NavigateOptions) => {
    if (options) setRiskIntent(options);
    if (viewFromHash(window.location.hash) === next && window.location.hash) {
      // Same view: no hashchange will fire, so apply directly.
      setView(next);
      return;
    }
    window.location.hash = next;
  }, []);

  const clearRiskIntent = useCallback(() => setRiskIntent(null), []);

  const value = useMemo(
    () => ({ view, navigate, riskIntent, clearRiskIntent }),
    [view, navigate, riskIntent, clearRiskIntent]
  );
  return <ViewContext.Provider value={value}>{children}</ViewContext.Provider>;
}

export function useView(): ViewContextValue {
  const value = useContext(ViewContext);
  if (!value) throw new Error("useView must be used inside <ViewProvider>");
  return value;
}
