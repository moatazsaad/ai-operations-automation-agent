// Subscribes to a CSS media query. False during the server render (the
// static export has no viewport), then the real answer once mounted.
"use client";

import { useSyncExternalStore } from "react";

export function useMediaQuery(query: string): boolean {
  return useSyncExternalStore(
    (onChange) => {
      const list = window.matchMedia(query);
      list.addEventListener("change", onChange);
      return () => list.removeEventListener("change", onChange);
    },
    () => window.matchMedia(query).matches,
    () => false
  );
}

/** Wide enough to show the agent beside the page instead of over it. */
export const AGENT_DOCK_QUERY = "(min-width: 1360px)";
