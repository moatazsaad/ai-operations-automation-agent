// The risk spectrum: the whole register at a glance. One line per risk, in
// the server's rank order (never re-sorted); colour is severity, height is
// money exposure (square-root scaled, so one large order doesn't flatten
// the rest). A mark above a line means the agent analysed that risk in the
// latest review - agent-coloured when an action from it awaits a decision.
//
// One tab stop for the whole strip; arrow keys move along it, Enter opens
// the risk in the register.
"use client";

import { useMemo, useRef, useState } from "react";
import { formatMoneyCompact } from "@/lib/format";
import type { Risk, RiskReviewDetail } from "@/lib/types";
import { cn } from "@/lib/utils";
import { riskTypeLabel } from "./risk-badges";

const FILL: Record<Risk["severity"], string> = {
  critical: "bg-sev-critical",
  high: "bg-sev-high",
  medium: "bg-sev-medium",
  low: "bg-sev-low",
};

export function RiskSpectrum({
  risks,
  review,
  scanning = false,
  onOpen,
  height = 56,
}: {
  risks: Risk[];
  review?: RiskReviewDetail | null;
  /** A review is running: sweep the top-ranked lines it investigates. */
  scanning?: boolean;
  onOpen: (risk: Risk) => void;
  height?: number;
}) {
  const [active, setActive] = useState<number | null>(null);
  const [focusIndex, setFocusIndex] = useState(0);
  const refs = useRef<(HTMLButtonElement | null)[]>([]);

  const maxExposure = useMemo(() => Math.max(...risks.map((r) => r.value_at_risk), 1), [risks]);

  const marks = useMemo(() => {
    const analysed = new Set<string>();
    const pending = new Set<string>();
    if (review) {
      for (const f of review.findings) if (f.analysis_status === "analyzed") analysed.add(f.risk.risk_key);
      for (const a of review.actions) if (a.status === "proposed") pending.add(a.risk_key);
    }
    return { analysed, pending };
  }, [review]);

  // How far the scan sweeps: as many risks as the last review analysed,
  // or the top five if there's no review to go by.
  const scanCount = Math.min(Math.max(review?.findings.filter((f) => f.analysis_status !== "not_selected").length ?? 5, 1), risks.length);

  if (risks.length === 0) return null;

  function move(to: number) {
    const next = Math.min(Math.max(to, 0), risks.length - 1);
    setFocusIndex(next);
    setActive(next);
    refs.current[next]?.focus();
  }

  const shown = active !== null ? risks[active] : null;

  return (
    <div className="relative">
      <div
        role="group"
        aria-label={`Risk spectrum: ${risks.length} risks in rank order. Use the arrow keys to move, Enter to open.`}
        className="relative flex items-end gap-[2px]"
        style={{ height: height + 10 }}
        onMouseLeave={() => setActive(null)}
      >
        {risks.map((risk, i) => {
          const h = 0.18 + 0.82 * Math.sqrt(risk.value_at_risk / maxExposure);
          const analysed = marks.analysed.has(risk.risk_key);
          const pending = marks.pending.has(risk.risk_key);
          return (
            <button
              key={risk.risk_key}
              ref={(el) => {
                refs.current[i] = el;
              }}
              type="button"
              tabIndex={i === focusIndex ? 0 : -1}
              aria-label={`Rank ${i + 1}, ${risk.severity}: ${risk.title}${analysed ? ". Analysed by the agent" : ""}${pending ? ", action awaiting approval" : ""}`}
              onMouseEnter={() => setActive(i)}
              onFocus={() => {
                setActive(i);
                setFocusIndex(i);
              }}
              onBlur={() => setActive(null)}
              onClick={() => onOpen(risk)}
              onKeyDown={(e) => {
                if (e.key === "ArrowRight" || e.key === "ArrowDown") {
                  e.preventDefault();
                  move(i + 1);
                } else if (e.key === "ArrowLeft" || e.key === "ArrowUp") {
                  e.preventDefault();
                  move(i - 1);
                } else if (e.key === "Home") {
                  e.preventDefault();
                  move(0);
                } else if (e.key === "End") {
                  e.preventDefault();
                  move(risks.length - 1);
                }
              }}
              className="group relative flex h-full min-w-0 flex-1 cursor-pointer items-end justify-center outline-none"
            >
              <span
                aria-hidden="true"
                className={cn(
                  "block w-full max-w-[6px] rounded-t-[2px] transition-[opacity,transform] duration-150",
                  FILL[risk.severity],
                  active !== null && active !== i ? "opacity-35" : "opacity-100",
                  active === i && "scale-x-[1.6]",
                  "group-focus-visible:ring-2 group-focus-visible:ring-ring group-focus-visible:ring-offset-2 group-focus-visible:ring-offset-surface"
                )}
                style={{ height: `${h * height}px` }}
              />
              {(analysed || pending) && (
                <span
                  aria-hidden="true"
                  className={cn(
                    "absolute top-0 left-1/2 size-[5px] -translate-x-1/2 rotate-45 rounded-[1px]",
                    pending ? "bg-agent" : "bg-foreground/45"
                  )}
                />
              )}
            </button>
          );
        })}

        {scanning && (
          <span
            aria-hidden="true"
            className="pointer-events-none absolute inset-y-0 left-0 overflow-hidden rounded-sm"
            style={{ width: `${(scanCount / risks.length) * 100}%` }}
          >
            <span className="absolute inset-0 bg-agent/10" />
            <span className="animate-scan absolute inset-y-0 w-1/2 bg-gradient-to-r from-transparent via-agent/35 to-transparent" />
          </span>
        )}
      </div>

      <div className="mt-2 flex min-h-9 items-start justify-between gap-4 text-xs" aria-live="polite">
        {shown ? (
          <p className="min-w-0">
            <span className="figure mr-2 text-muted-foreground">#{String(risks.indexOf(shown) + 1).padStart(2, "0")}</span>
            <span className="font-medium">{shown.title}</span>
            <span className="block text-muted-foreground">
              {riskTypeLabel(shown.risk_type)}
              {shown.value_at_risk > 0 && ` · ${formatMoneyCompact(shown.value_at_risk)} exposure`}
              {shown.urgency_days > 0 && ` · ${shown.urgency_days} days late`}
              {marks.pending.has(shown.risk_key)
                ? " · action awaiting approval"
                : marks.analysed.has(shown.risk_key)
                  ? " · analysed by the agent"
                  : ""}
            </span>
          </p>
        ) : (
          <p className="text-muted-foreground">
            Each line is one risk in rank order. Height is exposure, colour is severity
            {review ? "; a mark above means the agent analysed it." : "."} Hover or use the arrow keys.
          </p>
        )}
        <p className="tabular hidden shrink-0 text-muted-foreground @2xl:block" aria-hidden="true">
          #1 → #{risks.length}
        </p>
      </div>
    </div>
  );
}
