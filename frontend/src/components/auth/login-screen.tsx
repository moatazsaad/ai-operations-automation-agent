// Sign-in screen shown instead of the dashboard when there's no session.
// It is the first thing a visitor sees, so the left half says what the
// product is; the right half signs in. Credentials go straight to POST
// /auth/login; the server replies with an HttpOnly cookie, so nothing
// sensitive is ever held in component state beyond the moment of submission.
"use client";

import { useState } from "react";
import { motion } from "motion/react";
import { ArrowRight, Database, ListOrdered, Loader2, ShieldCheck, Sparkles } from "lucide-react";
import { Button } from "@/components/ui/button";
import { ThemeToggle } from "@/components/theme-toggle";
import { LogoMark } from "@/components/brand/logo-mark";
import { setWantsOperatorSignIn, useGuestSession, useLogin, useSession } from "@/hooks/use-session";
import { DATA_MODE, DATA_MODE_LABEL } from "@/lib/data-mode";

const CAPABILITIES = [
  { icon: Database, text: "Live supplier, inventory and purchase-order data" },
  { icon: ListOrdered, text: "Risks detected and ranked by fixed, auditable rules" },
  { icon: Sparkles, text: "An AI agent that investigates through read-only tools" },
  { icon: ShieldCheck, text: "Every proposed action waits for human approval" },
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
    <div className="grid grid-cols-1 min-h-dvh flex-1 lg:grid-cols-[minmax(0,1.15fr)_minmax(0,1fr)]">
      {/* Story */}
      <section className="relative overflow-hidden border-b border-hairline px-6 py-10 sm:px-10 lg:border-r lg:border-b-0 lg:px-14 lg:py-14">
        <div aria-hidden="true" className="dot-grid pointer-events-none absolute inset-0" />
        <div className="relative flex h-full flex-col">
          <div className="flex items-center gap-2.5">
            <LogoMark className="h-8 w-8" animated />
            <span className="leading-none">
              <span className="block text-sm font-semibold tracking-tight">Control Tower</span>
              <span className="eyebrow mt-0.5 block !text-[0.5625rem] text-muted-foreground">AI Procurement</span>
            </span>
          </div>

          <div className="my-auto max-w-xl py-12 lg:py-0">
            <motion.h1
              initial={{ opacity: 0, y: 10 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.5 }}
              className="font-display text-[2.6rem] leading-[1.02] tracking-[-0.02em] text-balance sm:text-[3.5rem]"
            >
              AI Procurement Control Tower
            </motion.h1>
            <motion.p
              initial={{ opacity: 0, y: 10 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ delay: 0.08, duration: 0.5 }}
              className="mt-5 text-base leading-relaxed text-muted-foreground"
            >
              Supplier delays, stock-outs and spend in one place - with an operations agent you can question in
              plain English, and a risk review that proposes actions for a person to approve.
            </motion.p>
            <ul className="mt-8 space-y-3">
              {CAPABILITIES.map(({ icon: Icon, text }, i) => (
                <motion.li
                  key={text}
                  initial={{ opacity: 0, x: -6 }}
                  animate={{ opacity: 1, x: 0 }}
                  transition={{ delay: 0.15 + i * 0.07 }}
                  className="flex items-center gap-3 text-sm"
                >
                  <span className="flex size-7 shrink-0 items-center justify-center rounded-lg border border-hairline bg-surface">
                    <Icon className="size-3.5" />
                  </span>
                  {text}
                </motion.li>
              ))}
            </ul>
          </div>

          <p className="text-xs text-muted-foreground">
            FastAPI · PostgreSQL · MCP · Next.js — {DATA_MODE_LABEL[DATA_MODE].short.toLowerCase()}
          </p>
        </div>
      </section>

      {/* Sign in */}
      <section className="relative flex items-center justify-center px-6 py-12 sm:px-10">
        <div className="absolute top-4 right-4">
          <ThemeToggle />
        </div>
        <motion.div
          initial={{ opacity: 0, y: 12 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ delay: 0.1, duration: 0.5 }}
          className="w-full max-w-sm"
        >
          <h2 className="text-xl font-semibold tracking-tight">Sign in</h2>
          <p className="mt-1 text-sm text-muted-foreground">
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
                className={INPUT}
              />
            </Field>

            {isError && (
              <p role="alert" className="rounded-lg border border-destructive/30 bg-destructive/8 px-3 py-2 text-sm text-destructive">
                {error.message}
              </p>
            )}

            <Button type="submit" size="lg" className="group h-10 w-full" disabled={isPending}>
              {isPending ? (
                <>
                  <Loader2 className="animate-spin" /> Signing in...
                </>
              ) : (
                <>
                  Sign in <ArrowRight className="transition-transform group-hover:translate-x-0.5" />
                </>
              )}
            </Button>
          </form>

          {guestAvailable && (
            <Button
              type="button"
              variant="outline"
              size="lg"
              className="mt-3 h-10 w-full"
              disabled={guest.isPending}
              onClick={() => {
                setWantsOperatorSignIn(false);
                guest.mutate();
              }}
            >
              {guest.isPending ? <Loader2 className="animate-spin" /> : null}
              Back to the public demo
            </Button>
          )}

          <p className="mt-6 text-xs leading-relaxed text-muted-foreground">
            Your session is an HttpOnly cookie - this page never stores your password or a token.
          </p>
        </motion.div>
      </section>
    </div>
  );
}

const INPUT =
  "h-10 w-full rounded-lg border border-input bg-surface px-3 text-sm outline-none transition-shadow focus:border-primary/50 focus:ring-3 focus:ring-primary/15 disabled:opacity-60";

function Field({ label, htmlFor, children }: { label: string; htmlFor: string; children: React.ReactNode }) {
  return (
    <div className="space-y-1.5">
      <label htmlFor={htmlFor} className="text-sm font-medium">
        {label}
      </label>
      {children}
    </div>
  );
}
