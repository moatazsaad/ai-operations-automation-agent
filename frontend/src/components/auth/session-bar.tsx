// Who's signed in, whether the session is read-only, and sign-out. A guest
// of the public demo gets a "Sign in" link instead, for the operator.
"use client";

import { LogIn, LogOut, Loader2, Lock } from "lucide-react";
import { Button } from "@/components/ui/button";
import { setWantsOperatorSignIn, useLogout, useSession } from "@/hooks/use-session";

export function SessionBar() {
  const { username, isOperator, isGuest } = useSession();
  const { mutate: logout, isPending } = useLogout();

  const name = isGuest ? "Guest" : username;
  const title = isOperator
    ? "Operator: full access"
    : isGuest
      ? "Public demo: read-only. Ask the agent and generate the report; risk-review decisions are disabled."
      : "Demo: read-only. Operator actions are disabled.";

  function handleClick() {
    if (isGuest) setWantsOperatorSignIn(true);
    logout();
  }

  return (
    <div className="flex min-w-0 items-center gap-1">
      <div
        className="flex min-w-0 items-center gap-2 rounded-full border border-hairline bg-surface py-1 pr-2.5 pl-1"
        title={title}
      >
        <span
          aria-hidden="true"
          className="flex size-6 shrink-0 items-center justify-center rounded-full bg-foreground text-[0.6875rem] font-semibold uppercase text-background"
        >
          {name?.charAt(0) ?? "?"}
        </span>
        <span className="hidden max-w-[10rem] truncate text-xs font-medium sm:inline">{name}</span>
        <span
          className={`eyebrow flex items-center gap-1 rounded-full px-1.5 py-0.5 !text-[0.625rem] ${
            isOperator ? "bg-primary/12 text-primary" : "bg-muted text-muted-foreground"
          }`}
        >
          {!isOperator && <Lock className="size-2.5" aria-hidden="true" />}
          {isOperator ? "Operator" : "Read-only"}
        </span>
      </div>
      <Button
        variant="ghost"
        size="icon-sm"
        onClick={handleClick}
        disabled={isPending}
        aria-label={isGuest ? "Operator sign in" : "Sign out"}
        title={isGuest ? "Operator sign in" : "Sign out"}
      >
        {isPending ? <Loader2 className="animate-spin" /> : isGuest ? <LogIn /> : <LogOut />}
      </Button>
    </div>
  );
}
