// The product mark: a control tower's radar - three range rings, a sweep,
// and one contact. Drawn in currentColor so it follows the theme.
export function LogoMark({ className = "h-7 w-7", animated = false }: { className?: string; animated?: boolean }) {
  return (
    <svg viewBox="0 0 32 32" fill="none" aria-hidden="true" className={className}>
      <rect x="0.5" y="0.5" width="31" height="31" rx="8.5" className="fill-foreground" />
      <circle cx="16" cy="16" r="10" className="stroke-background/25" strokeWidth="1" />
      <circle cx="16" cy="16" r="6.25" className="stroke-background/40" strokeWidth="1" />
      <circle cx="16" cy="16" r="2.5" className="stroke-background/70" strokeWidth="1" />
      <g className={animated ? "origin-center animate-[spin_6s_linear_infinite] motion-reduce:animate-none" : ""}>
        <path d="M16 16 L16 6 A10 10 0 0 1 24.66 11 Z" className="fill-primary/55" />
        <line x1="16" y1="16" x2="16" y2="6" className="stroke-primary" strokeWidth="1.25" strokeLinecap="round" />
      </g>
      <circle cx="21.2" cy="10.4" r="1.5" className="fill-primary" />
    </svg>
  );
}
