// Decides whether to render the dashboard or the login screen. The server
// is the real authority - this only avoids rendering a dashboard whose
// every request would 401.
//
// When the server runs a public demo (PUBLIC_DEMO), a signed-out visitor
// gets a read-only guest session automatically instead of the login screen,
// unless they asked to sign in as an operator.
"use client";

import { useEffect } from "react";
import { RotateCw } from "lucide-react";
import { Button } from "@/components/ui/button";
import { useGuestSession, useSession, wantsOperatorSignIn } from "@/hooks/use-session";
import { LoginScreen } from "@/components/auth/login-screen";
import { LogoMark } from "@/components/brand/logo-mark";

export function AuthGate({ children }: { children: React.ReactNode }) {
  const { isLoading, isAuthenticated, guestAvailable, isError, error, retry, isRetrying } = useSession();
  const guest = useGuestSession();

  // Wait for the session check so a guest login cannot replace an operator session.
  const startGuest = !isLoading && !isAuthenticated && guestAvailable && !wantsOperatorSignIn();
  const { mutate: startGuestSession, isIdle } = guest;

  useEffect(() => {
    if (startGuest && isIdle) startGuestSession();
  }, [startGuest, isIdle, startGuestSession]);

  if (isLoading || (startGuest && !guest.isError)) {
    return (
      <div className="flex min-h-dvh flex-col items-center justify-center gap-4" role="status">
        <LogoMark className="size-10" animated />
        <span className="text-[0.8125rem] text-muted-foreground">Connecting to the control tower…</span>
      </div>
    );
  }

  // The session check itself failed (server down, bad response). Say so,
  // rather than showing a login form that can't work either.
  if (isError && !isAuthenticated) {
    return (
      <div className="flex min-h-dvh flex-col items-center justify-center gap-3 px-6 text-center" role="alert">
        <LogoMark className="size-10" />
        <p className="mt-2 text-base font-semibold">Can&apos;t reach the control tower right now</p>
        <p className="max-w-sm text-sm text-muted-foreground">{error?.message}</p>
        <Button variant="outline" onClick={() => retry()} disabled={isRetrying} className="mt-2">
          <RotateCw className={isRetrying ? "animate-spin" : ""} /> Try again
        </Button>
      </div>
    );
  }

  if (!isAuthenticated) {
    return <LoginScreen />;
  }

  return <>{children}</>;
}
