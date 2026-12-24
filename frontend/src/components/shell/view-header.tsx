// The top of every view: an optional eyebrow, the title (which takes focus
// after navigation so screen readers announce the view), one line on what
// the view is for, and the view's primary actions.
export function ViewHeader({
  eyebrow,
  title,
  description,
  actions,
}: {
  eyebrow?: React.ReactNode;
  title: string;
  description?: React.ReactNode;
  actions?: React.ReactNode;
}) {
  return (
    <header className="mb-7 flex flex-wrap items-end justify-between gap-x-8 gap-y-4">
      <div className="min-w-0 max-w-3xl">
        {eyebrow && <p className="eyebrow mb-2 text-muted-foreground">{eyebrow}</p>}
        <h1 id="view-title" tabIndex={-1} className="text-[1.625rem] leading-tight font-semibold tracking-[-0.025em] sm:text-[1.875rem]">
          {title}
        </h1>
        {description && (
          <p className="mt-2 text-[0.9375rem] leading-relaxed text-muted-foreground text-pretty">{description}</p>
        )}
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
    </header>
  );
}
