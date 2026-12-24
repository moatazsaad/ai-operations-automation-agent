// The product mark: a control tower's radar - range rings, a sweep and one
// contact - on an ink tile. Fixed colours rather than theme tokens, so the
// mark reads the same in light and dark mode, like any logo.
const INK = "oklch(0.2 0.012 265)";
const SIGNAL = "oklch(0.7 0.16 276)";

export function LogoMark({ className = "h-7 w-7", animated = false }: { className?: string; animated?: boolean }) {
  return (
    <svg viewBox="0 0 32 32" fill="none" aria-hidden="true" className={className}>
      <rect x="0.5" y="0.5" width="31" height="31" rx="8" fill={INK} />
      <rect x="0.5" y="0.5" width="31" height="31" rx="8" stroke="white" strokeOpacity="0.1" className="hidden dark:block" />
      <circle cx="16" cy="16" r="10" stroke="white" strokeOpacity="0.16" strokeWidth="1" />
      <circle cx="16" cy="16" r="6.25" stroke="white" strokeOpacity="0.3" strokeWidth="1" />
      <circle cx="16" cy="16" r="1.6" fill="white" fillOpacity="0.85" />
      <g
        style={{ transformOrigin: "16px 16px" }}
        className={animated ? "animate-[spin_5s_linear_infinite] motion-reduce:animate-none" : ""}
      >
        <path d="M16 16 L16 6 A10 10 0 0 1 24.66 11 Z" fill={SIGNAL} fillOpacity="0.4" />
        <line x1="16" y1="16" x2="16" y2="6" stroke={SIGNAL} strokeWidth="1.4" strokeLinecap="round" />
      </g>
      <circle cx="21.4" cy="10.2" r="1.7" fill={SIGNAL} />
    </svg>
  );
}
