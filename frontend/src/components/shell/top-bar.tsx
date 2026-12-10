// The sticky top bar: product mark, section navigation with scroll-spy,
// the data-source label, the session and the theme toggle. On phones the
// navigation becomes a second, horizontally scrolling row.
"use client";

import { LogoMark } from "@/components/brand/logo-mark";
import { SessionBar } from "@/components/auth/session-bar";
import { ThemeToggle } from "@/components/theme-toggle";
import { useActiveSection } from "@/hooks/use-active-section";
import { DATA_MODE, DATA_MODE_LABEL } from "@/lib/data-mode";

export const NAV_ITEMS = [
  { id: "agent", label: "Agent" },
  { id: "overview", label: "Overview" },
  { id: "risk", label: "Risk review" },
  { id: "analytics", label: "Analytics" },
  { id: "data", label: "Data" },
  { id: "reports", label: "Reports" },
] as const;

const NAV_IDS = NAV_ITEMS.map((item) => item.id);

export function TopBar() {
  const active = useActiveSection(NAV_IDS);

  return (
    <header className="sticky top-0 z-40 border-b border-hairline bg-background/80 backdrop-blur-xl supports-[backdrop-filter]:bg-background/65">
      <div className="mx-auto flex h-14 w-full max-w-[1320px] items-center gap-4 px-4 sm:px-6">
        <a href="#agent" className="flex shrink-0 items-center gap-2.5" aria-label="AI Procurement Control Tower - top">
          <LogoMark className="h-7 w-7" />
          <span className="hidden leading-none sm:block">
            <span className="block text-[0.8125rem] font-semibold tracking-tight">Control Tower</span>
            <span className="eyebrow mt-0.5 block !text-[0.5625rem] text-muted-foreground">AI Procurement</span>
          </span>
        </a>

        <nav aria-label="Sections" className="hidden flex-1 justify-center lg:flex">
          <NavLinks active={active} />
        </nav>

        <div className="ml-auto flex min-w-0 items-center gap-2">
          <DataModePill />
          <SessionBar />
          <ThemeToggle />
        </div>
      </div>

      <nav aria-label="Sections" className="scrollbar-none overflow-x-auto border-t border-hairline lg:hidden">
        <div className="flex w-max gap-1 px-3 py-1.5">
          <NavLinks active={active} />
        </div>
      </nav>
    </header>
  );
}

function NavLinks({ active }: { active: string | null }) {
  return (
    <ul className="flex items-center gap-0.5">
      {NAV_ITEMS.map((item) => {
        const isActive = active === item.id;
        return (
          <li key={item.id}>
            <a
              href={`#${item.id}`}
              aria-current={isActive ? "location" : undefined}
              className={`relative block rounded-md px-3 py-1.5 text-[0.8125rem] font-medium transition-colors ${
                isActive ? "text-foreground" : "text-muted-foreground hover:text-foreground"
              }`}
            >
              {item.label}
              <span
                aria-hidden="true"
                className={`absolute inset-x-3 -bottom-[9px] h-px bg-foreground transition-opacity duration-300 max-lg:hidden ${
                  isActive ? "opacity-100" : "opacity-0"
                }`}
              />
              {isActive && <span aria-hidden="true" className="absolute inset-0 -z-10 rounded-md bg-muted lg:hidden" />}
            </a>
          </li>
        );
      })}
    </ul>
  );
}

export function DataModePill({ className = "" }: { className?: string }) {
  const label = DATA_MODE_LABEL[DATA_MODE];
  const isDemo = DATA_MODE === "demo";
  return (
    <span
      title={label.long}
      className={`hidden shrink-0 items-center gap-1.5 rounded-full border px-2.5 py-1 text-[0.6875rem] font-medium md:inline-flex ${
        isDemo
          ? "border-sev-medium/40 bg-sev-medium/10 text-foreground/80"
          : "border-positive/40 bg-positive/10 text-foreground/80"
      } ${className}`}
    >
      <span aria-hidden="true" className={`size-1.5 rounded-full ${isDemo ? "bg-sev-medium" : "bg-positive"}`} />
      {label.short}
    </span>
  );
}
