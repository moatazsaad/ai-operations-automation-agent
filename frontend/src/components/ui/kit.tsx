// The small layout pieces every view is built from: a panel with a header,
// notices, empty states, a keyboard hint, a search field and filter chips.
// Kept in one file because each is a few lines and they're always used
// together.
import { AlertTriangle, Info, Search, X, XCircle } from "lucide-react";
import type { LucideIcon } from "lucide-react";
import { cn } from "@/lib/utils";

export function Panel({
  title,
  description,
  actions,
  footer,
  children,
  className,
  bodyClassName,
  as: Tag = "section",
  id,
}: {
  title?: React.ReactNode;
  description?: React.ReactNode;
  actions?: React.ReactNode;
  footer?: React.ReactNode;
  children: React.ReactNode;
  className?: string;
  bodyClassName?: string;
  as?: "section" | "div" | "article" | "figure";
  id?: string;
}) {
  const headingId = id ? `${id}-title` : undefined;
  return (
    <Tag id={id} aria-labelledby={title ? headingId : undefined} className={cn("panel flex min-w-0 flex-col", className)}>
      {(title || actions) && (
        <header className="flex flex-wrap items-start justify-between gap-x-4 gap-y-2 px-5 pt-4 pb-3">
          <div className="min-w-0">
            {title && (
              <h2 id={headingId} className="text-[0.9375rem] font-semibold tracking-[-0.01em]">
                {title}
              </h2>
            )}
            {description && <p className="mt-0.5 text-[0.8125rem] text-muted-foreground text-pretty">{description}</p>}
          </div>
          {actions && <div className="flex shrink-0 items-center gap-2">{actions}</div>}
        </header>
      )}
      <div className={cn("min-w-0 flex-1", bodyClassName)}>{children}</div>
      {footer && <footer className="border-t border-hairline px-5 py-3">{footer}</footer>}
    </Tag>
  );
}

type Tone = "info" | "warn" | "error";

const NOTICE: Record<Tone, { icon: LucideIcon; className: string; iconClass: string }> = {
  info: { icon: Info, className: "border-hairline bg-sunken", iconClass: "text-muted-foreground" },
  warn: {
    icon: AlertTriangle,
    className: "border-sev-medium/45 bg-sev-medium/10",
    iconClass: "text-sev-medium-ink",
  },
  error: {
    icon: XCircle,
    className: "border-destructive/30 bg-destructive/[0.06]",
    iconClass: "text-destructive",
  },
};

/** An inline message. Errors are announced (role=alert); the rest aren't. */
export function Notice({
  tone = "info",
  title,
  children,
  action,
  className,
}: {
  tone?: Tone;
  title?: React.ReactNode;
  children?: React.ReactNode;
  action?: React.ReactNode;
  className?: string;
}) {
  const { icon: Icon, className: toneClass, iconClass } = NOTICE[tone];
  return (
    <div
      role={tone === "error" ? "alert" : undefined}
      className={cn("flex items-start gap-3 rounded-lg border px-4 py-3 text-sm", toneClass, className)}
    >
      <Icon aria-hidden="true" className={cn("mt-0.5 size-4 shrink-0", iconClass)} />
      <div className="min-w-0 flex-1">
        {title && <p className="font-medium text-foreground">{title}</p>}
        {children && <div className={cn("text-muted-foreground", title && "mt-0.5")}>{children}</div>}
      </div>
      {action && <div className="shrink-0 self-center">{action}</div>}
    </div>
  );
}

export function EmptyState({
  icon: Icon,
  title,
  children,
  action,
  className,
}: {
  icon?: LucideIcon;
  title: React.ReactNode;
  children?: React.ReactNode;
  action?: React.ReactNode;
  className?: string;
}) {
  return (
    <div className={cn("flex flex-col items-center px-6 py-12 text-center", className)}>
      {Icon && (
        <span className="mb-3 flex size-10 items-center justify-center rounded-xl border border-hairline bg-sunken text-muted-foreground">
          <Icon className="size-[18px]" aria-hidden="true" />
        </span>
      )}
      <p className="text-sm font-medium">{title}</p>
      {children && <p className="mt-1 max-w-sm text-[0.8125rem] text-muted-foreground text-pretty">{children}</p>}
      {action && <div className="mt-4">{action}</div>}
    </div>
  );
}

export function Kbd({ children, className }: { children: React.ReactNode; className?: string }) {
  return (
    <kbd
      className={cn(
        "inline-flex h-5 min-w-5 items-center justify-center rounded border border-border bg-surface px-1 font-mono text-[0.625rem] font-medium text-muted-foreground shadow-[0_1px_0_var(--border)]",
        className
      )}
    >
      {children}
    </kbd>
  );
}

export function SearchField({
  value,
  onChange,
  label,
  placeholder,
  className,
}: {
  value: string;
  onChange: (value: string) => void;
  label: string;
  placeholder: string;
  className?: string;
}) {
  return (
    <label className={cn("relative block", className)}>
      <span className="sr-only">{label}</span>
      <Search
        aria-hidden="true"
        className="pointer-events-none absolute top-1/2 left-2.5 size-3.5 -translate-y-1/2 text-muted-foreground"
      />
      <input
        type="search"
        value={value}
        onChange={(e) => onChange(e.target.value)}
        onKeyDown={(e) => {
          if (e.key === "Escape" && value) {
            e.stopPropagation();
            onChange("");
          }
        }}
        placeholder={placeholder}
        className="h-8 w-full rounded-md border border-input bg-surface pr-8 pl-8 text-[0.8125rem] outline-none transition-shadow placeholder:text-muted-foreground focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/20 focus-visible:outline-none [&::-webkit-search-cancel-button]:hidden"
      />
      {value && (
        <button
          type="button"
          onClick={() => onChange("")}
          aria-label="Clear search"
          className="absolute top-1/2 right-1.5 flex size-5 -translate-y-1/2 items-center justify-center rounded text-muted-foreground hover:bg-muted hover:text-foreground"
        >
          <X className="size-3" />
        </button>
      )}
    </label>
  );
}

export function Chip({
  active,
  onClick,
  children,
  className,
}: {
  active: boolean;
  onClick: () => void;
  children: React.ReactNode;
  className?: string;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      aria-pressed={active}
      className={cn(
        "inline-flex h-7 items-center gap-1.5 rounded-full border px-2.5 text-xs font-medium whitespace-nowrap transition-colors",
        active
          ? "border-foreground/15 bg-foreground text-background [&_.chip-count]:text-background/70"
          : "border-border bg-surface text-muted-foreground hover:border-foreground/20 hover:text-foreground",
        className
      )}
    >
      {children}
    </button>
  );
}

/** A count that sits after a label: tabular so it doesn't jitter. */
export function Count({ children, className }: { children: React.ReactNode; className?: string }) {
  return <span className={cn("chip-count tabular text-muted-foreground", className)}>{children}</span>;
}

/** A loading placeholder. A span, so it's valid inside text elements too. */
export function Skeleton({ className, style }: { className?: string; style?: React.CSSProperties }) {
  return <span aria-hidden="true" className={cn("loading-block block rounded-md", className)} style={style} />;
}
