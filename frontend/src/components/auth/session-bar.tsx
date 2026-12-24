// Who's signed in, what they may do, and sign-out. A guest of the public
// demo gets "Operator sign in" instead.
"use client";

import { LogIn, LogOut, Loader2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { setWantsOperatorSignIn, useLogout, useSession } from "@/hooks/use-session";
import { cn } from "@/lib/utils";

function useSessionLabels() {
  const { username, isOperator, isGuest } = useSession();
  const name = isGuest ? "Guest" : (username ?? "Unknown");
  const role = isOperator ? "Operator" : "Read-only";
  const detail = isOperator
    ? "Full access: run reviews and decide actions."
    : isGuest
      ? "Public demo: ask the agent and generate the report. Review decisions are disabled."
      : "Demo account: operator actions are disabled.";
  return { name, role, detail, isOperator, isGuest };
}

function useSignOut() {
  const { isGuest } = useSession();
  const { mutate: logout, isPending } = useLogout();
  return {
    isPending,
    signOut: () => {
      if (isGuest) setWantsOperatorSignIn(true);
      logout();
    },
  };
}

function Avatar({ name, className }: { name: string; className?: string }) {
  return (
    <span
      aria-hidden="true"
      className={cn(
        "flex size-7 shrink-0 items-center justify-center rounded-full bg-foreground text-[0.6875rem] font-semibold uppercase text-background",
        className
      )}
    >
      {name.charAt(0)}
    </span>
  );
}

/** The sidebar footer: name, role and the sign-out button. */
export function SessionCard() {
  const { name, role, detail, isOperator, isGuest } = useSessionLabels();
  const { signOut, isPending } = useSignOut();
  const label = isGuest ? "Operator sign in" : "Sign out";

  return (
    <div className="flex items-center gap-2.5" title={detail}>
      <Avatar name={name} />
      <div className="min-w-0 flex-1 leading-tight">
        <p className="truncate text-[0.8125rem] font-medium">{name}</p>
        <p className={cn("text-[0.6875rem]", isOperator ? "text-agent-ink" : "text-muted-foreground")}>{role}</p>
      </div>
      <Button variant="ghost" size="icon-sm" onClick={signOut} disabled={isPending} aria-label={label} title={label}>
        {isPending ? <Loader2 className="animate-spin" /> : isGuest ? <LogIn /> : <LogOut />}
      </Button>
    </div>
  );
}

/** The compact form for the phone top bar. */
export function SessionBar() {
  const { name, role, detail, isGuest } = useSessionLabels();
  const { signOut, isPending } = useSignOut();
  const label = isGuest ? "Operator sign in" : `Sign out ${name}`;

  return (
    <div className="flex items-center gap-1">
      <span className="sr-only">
        Signed in as {name}, {role}.
      </span>
      <span title={`${name} · ${role}. ${detail}`}>
        <Avatar name={name} className="size-6 text-[0.625rem]" />
      </span>
      <Button variant="ghost" size="icon-sm" onClick={signOut} disabled={isPending} aria-label={label} title={label}>
        {isPending ? <Loader2 className="animate-spin" /> : isGuest ? <LogIn /> : <LogOut />}
      </Button>
    </div>
  );
}
