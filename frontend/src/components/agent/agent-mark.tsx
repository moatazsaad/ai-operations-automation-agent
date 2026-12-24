// The agent's mark: a signal - one point emitting two arcs - on the agent
// colour. When the agent is working the arcs pulse outward.
import { cn } from "@/lib/utils";

export function AgentMark({ size = "md", active = false, className }: { size?: "sm" | "md"; active?: boolean; className?: string }) {
  return (
    <span
      aria-hidden="true"
      className={cn(
        "relative inline-flex shrink-0 items-center justify-center rounded-[7px] bg-agent text-agent-foreground shadow-[inset_0_1px_0_oklch(1_0_0/20%)]",
        size === "sm" ? "size-6" : "size-8",
        className
      )}
    >
      <svg viewBox="0 0 16 16" fill="none" className={size === "sm" ? "size-3.5" : "size-4"}>
        <circle cx="5" cy="11" r="1.6" fill="currentColor" />
        <path
          d="M5 6.5a4.5 4.5 0 0 1 4.5 4.5"
          stroke="currentColor"
          strokeWidth="1.5"
          strokeLinecap="round"
          className={active ? "animate-[agent-arc_1.4s_ease-in-out_infinite]" : ""}
        />
        <path
          d="M5 2.75A8.25 8.25 0 0 1 13.25 11"
          stroke="currentColor"
          strokeWidth="1.5"
          strokeLinecap="round"
          opacity={0.55}
          className={active ? "animate-[agent-arc_1.4s_ease-in-out_0.25s_infinite]" : ""}
        />
      </svg>
    </span>
  );
}
