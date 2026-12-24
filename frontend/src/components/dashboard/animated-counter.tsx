// Counts a number up from 0 to its value on mount, instead of popping into
// view. Takes a plain number and an optional formatter so it can render
// "$33.6M" or "69.33%" while animating the underlying number. With reduced
// motion requested, it shows the final value straight away.
"use client";

import { useLayoutEffect, useRef } from "react";
import { animate } from "motion/react";

interface AnimatedCounterProps {
  value: number;
  formatter?: (n: number) => string;
  className?: string;
}

export function AnimatedCounter({ value, formatter, className }: AnimatedCounterProps) {
  const spanRef = useRef<HTMLSpanElement>(null);
  const from = useRef(0);

  // A layout effect, so the first frame is drawn before paint (no flash of
  // an empty span). The span's text belongs to this effect, not to React.
  useLayoutEffect(() => {
    const format = formatter ?? ((n: number) => Math.round(n).toLocaleString("en-US"));
    const el = spanRef.current;
    if (!el) return;

    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
      el.textContent = format(value);
      from.current = value;
      return;
    }

    // Updating the text directly keeps React out of the 60fps loop.
    el.textContent = format(from.current);
    const controls = animate(from.current, value, {
      duration: 0.9,
      ease: [0.22, 1, 0.36, 1],
      onUpdate: (latest) => {
        el.textContent = format(latest);
      },
    });
    from.current = value;
    return () => controls.stop();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [value]);

  return <span ref={spanRef} className={className} />;
}
