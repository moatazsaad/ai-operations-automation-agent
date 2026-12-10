// Who's signed in, whether the session is read-only, and sign-out.
"use client";

import { LogOut, Loader2, Lock } from "lucide-react";
import { Button } from "@/components/ui/button";
import { useLogout, useSession } from "@/hooks/use-session";

export function SessionBar() {
  const { username, isOperator } = useSession();
  const { mutate: logout, isPending } = useLogout();

  return (
    <div className="flex min-w-0 items-center gap-1">
      <div
        className="flex min-w-0 items-center gap-2 rounded-full border border-hairline bg-surface py-1 pr-2.5 pl-1"
        title={isOperator ? "Operator: full access" : "Demo: read-only. Operator actions are disabled."}
      >
        <span
          aria-hidden="true"
          className="flex size-6 shrink-0 items-center justify-center rounded-full bg-foreground text-[0.6875rem] font-semibold uppercase text-background"
        >
          {username?.charAt(0) ?? "?"}
        </span>
        <span className="hidden max-w-[10rem] truncate text-xs font-medium sm:inline">{username}</span>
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
        onClick={() => logout()}
        disabled={isPending}
        aria-label="Sign out"
        title="Sign out"
      >
        {isPending ? <Loader2 className="animate-spin" /> : <LogOut />}
      </Button>
    </div>
  );
}
