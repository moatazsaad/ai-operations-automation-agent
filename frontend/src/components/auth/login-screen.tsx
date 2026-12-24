// Sign-in screen shown instead of the dashboard when there's no session.
// It is the first thing a visitor sees, so the left half says what the
// product is - as the four-stage pipeline it actually runs - and the right
// half signs in. Credentials go straight to POST /auth/login; the server
// replies with an HttpOnly cookie, so nothing sensitive is ever held in
// component state beyond the moment of submission.
"use client";

import { useState } from "react";
import { motion } from "motion/react";
import { ArrowRight, Database, ListOrdered, Loader2, ShieldCheck } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Notice } from "@/components/ui/kit";
import { ThemeToggle } from "@/components/theme-toggle";
import { LogoMark } from "@/components/brand/logo-mark";
import { AgentMark } from "@/components/agent/agent-mark";
import { setWantsOperatorSignIn, useGuestSession, useLogin, useSession } from "@/hooks/use-session";
import { DATA_MODE, DATA_MODE_LABEL } from "@/lib/data-mode";

const PIPELINE = [
  { icon: Database, title: "Live records", text: "Suppliers, inventory and purchase orders in PostgreSQL." },
  { icon: ListOrdered, title: "Rules rank the risk", text: "Fixed, auditable rules decide what matters - not the model." },
  { icon: "agent" as const, title: "The agent investigates", text: "An LLM analyses the top risks through read-only MCP tools." },
  { icon: ShieldCheck, title: "A person approves", text: "Every proposed action waits for an operator, and is audited." },
];

export function LoginScreen() {
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const { mutate, isPending, isError, error } = useLogin();
  const { guestAvailable } = useSession();
  const guest = useGuestSession();

  function handleSubmit(event: React.FormEvent) {
    event.preventDefault();
    if (!username.trim() || !password) return;
    mutate({ username: username.trim(), password });
  }

  return (
    <div className="grid min-h-dvh grid-cols-1 lg:grid-cols-[minmax(0,1.1fr)_minmax(0,1fr)]">
      {/* Story */}
      <section className="relative overflow-hidden border-b border-hairline bg-sunken px-6 py-10 sm:px-12 lg:border-r lg:border-b-0 lg:px-16 lg:py-14">
        <div aria-hidden="true" className="grid-lattice pointer-events-none absolute inset-0" />
        <div aria-hidden="true" className="pointer-events-none absolute -top-48 -right-32 size-[34rem] rounded-full bg-agent/[0.08] blur-3xl" />
        <div className="relative flex h-full flex-col">
          <div className="flex items-center gap-2.5">
            <LogoMark className="size-8" animated />
            <span className="leading-none">
              <span className="block text-sm font-semibold tracking-[-0.01em]">Control Tower</span>
              <span className="mt-1 block text-xs text-muted-foreground">AI procurement</span>
            </span>
          </div>

          <div className="my-auto max-w-xl py-12 lg:py-0">
            <motion.h1
              initial={{ opacity: 0, y: 8 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.5, ease: [0.22, 1, 0.36, 1] }}
              className="text-[2.25rem] leading-[1.05] font-semibold tracking-[-0.04em] text-balance sm:text-[3rem]"
            >
              Procurement risk, found by rules, investigated by AI,{" "}
              <span className="text-muted-foreground">approved by people.</span>
            </motion.h1>
            <motion.p
              initial={{ opacity: 0, y: 8 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ delay: 0.08, duration: 0.5, ease: [0.22, 1, 0.36, 1] }}
              className="mt-5 max-w-lg text-[0.9375rem] leading-relaxed text-muted-foreground"
            >
              Supplier delays, stock-outs and spend in one place, with an operations agent you can question in plain
              English and a review that proposes actions for a person to approve.
            </motion.p>
            <ol className="mt-10 space-y-0">
              {PIPELINE.map((step, i) => (
                <motion.li
                  key={step.title}
                  initial={{ opacity: 0, x: -6 }}
                  animate={{ opacity: 1, x: 0 }}
                  transition={{ delay: 0.16 + i * 0.07, duration: 0.4 }}
                  className="relative flex gap-4 pb-5 last:pb-0"
                >
                  {i < PIPELINE.length - 1 && (
                    <span aria-hidden="true" className="absolute top-9 bottom-1 left-4 w-px bg-border" />
                  )}
                  {step.icon === "agent" ? (
                    <AgentMark />
                  ) : (
                    <span className="flex size-8 shrink-0 items-center justify-center rounded-[7px] border border-hairline bg-surface">
                      <step.icon className="size-4" aria-hidden="true" />
                    </span>
                  )}
                  <span className="pt-0.5">
                    <span className="block text-sm font-medium">
                      <span className="figure mr-1.5 text-xs text-muted-foreground">0{i + 1}</span>
                      {step.title}
                    </span>
                    <span className="block text-[0.8125rem] text-muted-foreground">{step.text}</span>
                  </span>
                </motion.li>
              ))}
            </ol>
          </div>

          <p className="figure text-xs text-muted-foreground">
            FastAPI · PostgreSQL · MCP · Next.js · {DATA_MODE_LABEL[DATA_MODE].short.toLowerCase()}
          </p>
        </div>
      </section>

      {/* Sign in */}
      <section className="relative flex items-center justify-center px-6 py-12 sm:px-10">
        <div className="absolute top-4 right-4">
          <ThemeToggle />
        </div>
        <motion.div
          initial={{ opacity: 0, y: 10 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ delay: 0.1, duration: 0.5, ease: [0.22, 1, 0.36, 1] }}
          className="w-full max-w-sm"
        >
          <h2 className="text-xl font-semibold tracking-[-0.02em]">Sign in</h2>
          <p className="mt-1.5 text-sm text-muted-foreground">
            Use an operator or demo account. Demo accounts can explore everything but can&apos;t run operational
            actions.
          </p>

          <form onSubmit={handleSubmit} className="mt-8 space-y-4">
            <Field label="Username" htmlFor="username">
              <input
                id="username"
                name="username"
                autoComplete="username"
                value={username}
                onChange={(e) => setUsername(e.target.value)}
                disabled={isPending}
                required
                aria-invalid={isError || undefined}
                className={INPUT}
              />
            </Field>
            <Field label="Password" htmlFor="password">
              <input
                id="password"
                name="password"
                type="password"
                autoComplete="current-password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                disabled={isPending}
                required
                aria-invalid={isError || undefined}
                className={INPUT}
              />
            </Field>

            {isError && <Notice tone="error">{error.message}</Notice>}

            <Button type="submit" size="lg" className="group w-full" disabled={isPending}>
              {isPending ? (
                <>
                  <Loader2 className="animate-spin" /> Signing in…
                </>
              ) : (
                <>
                  Sign in <ArrowRight className="transition-transform group-hover:translate-x-0.5" />
                </>
              )}
            </Button>
          </form>

          {guestAvailable && (
            <>
              <div className="my-5 flex items-center gap-3 text-xs text-muted-foreground" aria-hidden="true">
                <span className="h-px flex-1 bg-border" /> or <span className="h-px flex-1 bg-border" />
              </div>
              <Button
                type="button"
                variant="outline"
                size="lg"
                className="w-full"
                disabled={guest.isPending}
                onClick={() => {
                  setWantsOperatorSignIn(false);
                  guest.mutate();
                }}
              >
                {guest.isPending ? <Loader2 className="animate-spin" /> : null}
                Back to the public demo
              </Button>
              {guest.isError && (
                <Notice tone="error" className="mt-3">
                  {guest.error.message}
                </Notice>
              )}
            </>
          )}

          <p className="mt-8 text-xs leading-relaxed text-muted-foreground">
            Your session is an HttpOnly cookie - this page never stores your password or a token.
          </p>
        </motion.div>
      </section>
    </div>
  );
}

const INPUT =
  "h-10 w-full rounded-lg border border-input bg-surface px-3 text-sm outline-none transition-shadow focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/20 focus-visible:outline-none disabled:opacity-60 aria-invalid:border-destructive/60";

function Field({ label, htmlFor, children }: { label: string; htmlFor: string; children: React.ReactNode }) {
  return (
    <div className="space-y-1.5">
      <label htmlFor={htmlFor} className="text-[0.8125rem] font-medium">
        {label}
      </label>
      {children}
    </div>
  );
}
