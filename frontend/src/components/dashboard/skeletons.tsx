// Loading placeholders shaped like the section they stand in for, so the
// page doesn't visibly "jump" in layout once real data replaces them.

function Block({ className = "", style }: { className?: string; style?: React.CSSProperties }) {
  return <div className={`loading-block rounded-md ${className}`} style={style} />;
}

export function KpiSkeletons() {
  return (
    <div
      className="grid grid-cols-2 gap-px overflow-hidden rounded-2xl border border-hairline bg-hairline lg:grid-cols-[1.35fr_1.25fr_1fr_1fr_1fr]"
      aria-label="Loading headline figures"
      role="status"
    >
      {[0, 1, 2, 3, 4].map((i) => (
        <div key={i} className={`space-y-3 bg-surface p-6 ${i < 2 || i === 4 ? "max-lg:col-span-2" : ""}`}>
          <Block className="h-3 w-28" />
          <Block className="h-9 w-32" />
          <Block className="h-3 w-24" />
        </div>
      ))}
    </div>
  );
}

export function BriefingSkeletons() {
  return (
    <div className="grid grid-cols-1 gap-6 lg:grid-cols-[minmax(0,7fr)_minmax(0,5fr)]" aria-hidden="true">
      <div className="space-y-4 rounded-2xl border border-hairline bg-surface p-5">
        {[0, 1, 2, 3, 4].map((i) => (
          <Block key={i} className="h-5" style={{ width: `${88 - i * 9}%` }} />
        ))}
      </div>
      <div className="space-y-4 rounded-2xl border border-hairline bg-surface p-5">
        {[0, 1, 2, 3].map((i) => (
          <Block key={i} className="h-10" />
        ))}
      </div>
    </div>
  );
}

export function ChartSkeletons() {
  return (
    <div className="space-y-6" aria-hidden="true">
      <div className="rounded-2xl border border-hairline bg-surface p-6">
        <Block className="h-4 w-40" />
        <Block className="mt-6 h-[340px] w-full" />
      </div>
      <div className="grid grid-cols-1 gap-px overflow-hidden rounded-2xl border border-hairline bg-hairline md:grid-cols-2">
        {[0, 1, 2, 3].map((i) => (
          <div key={i} className="bg-surface p-6">
            <Block className="h-4 w-1/2" />
            <div className="mt-6 space-y-2.5">
              {[92, 80, 71, 64, 52, 45, 33].map((w, j) => (
                <Block key={j} className="h-4" style={{ width: `${w}%` }} />
              ))}
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}

export function TableSkeleton() {
  return (
    <div className="space-y-3" aria-hidden="true">
      <div className="flex gap-2">
        {[0, 1, 2, 3, 4, 5].map((i) => (
          <Block key={i} className="h-8 w-32" />
        ))}
      </div>
      <div className="overflow-hidden rounded-xl border border-hairline bg-surface">
        {[0, 1, 2, 3, 4, 5, 6].map((i) => (
          <div key={i} className="border-b border-hairline px-3 py-3 last:border-b-0">
            <Block className="h-4" />
          </div>
        ))}
      </div>
    </div>
  );
}
