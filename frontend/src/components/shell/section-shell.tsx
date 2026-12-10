// Every section below the hero: a numbered eyebrow, a title, one line on
// what the section is for, optional controls on the right, and a reveal
// that plays once when the section scrolls into view.
"use client";

import { motion } from "motion/react";

interface SectionShellProps {
  id: string;
  index: string;
  eyebrow: string;
  title: string;
  description?: React.ReactNode;
  actions?: React.ReactNode;
  children: React.ReactNode;
}

export function SectionShell({ id, index, eyebrow, title, description, actions, children }: SectionShellProps) {
  return (
    <section id={id} aria-labelledby={`${id}-title`} className="border-t border-hairline py-14 sm:py-16">
      <motion.div
        initial={{ opacity: 0, y: 14 }}
        whileInView={{ opacity: 1, y: 0 }}
        viewport={{ once: true, margin: "-80px" }}
        transition={{ duration: 0.45, ease: [0.22, 1, 0.36, 1] }}
      >
        <div className="flex flex-wrap items-end justify-between gap-x-8 gap-y-4">
          <div className="min-w-0 max-w-3xl">
            <p className="eyebrow text-muted-foreground">
              <span className="text-primary">{index}</span>
              <span className="mx-2 text-hairline">/</span>
              {eyebrow}
            </p>
            <h2 id={`${id}-title`} className="mt-3 text-[1.625rem] font-semibold tracking-[-0.02em] sm:text-3xl">
              {title}
            </h2>
            {description && (
              <p className="mt-2 text-[0.9375rem] leading-relaxed text-muted-foreground text-pretty">{description}</p>
            )}
          </div>
          {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
        </div>
        <div className="mt-8">{children}</div>
      </motion.div>
    </section>
  );
}
