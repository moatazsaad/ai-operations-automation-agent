// Shows who's signed in, whether they're read-only, and a sign-out button.
"use client";

import { LogOut, Loader2 } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { useLogout, useSession } from "@/hooks/use-session";

export function SessionBar() {
  const { username, isOperator } = useSession();
  const { mutate: logout, isPending } = useLogout();

  return (
    <div className="flex items-center gap-2">
      <Badge variant={isOperator ? "secondary" : "outline"}>
        {username}
        {!isOperator && " - read-only"}
      </Badge>
      <Button variant="ghost" size="sm" onClick={() => logout()} disabled={isPending}>
        {isPending ? <Loader2 className="h-4 w-4 animate-spin" /> : <LogOut className="h-4 w-4" />}
        Sign out
      </Button>
    </div>
  );
}
