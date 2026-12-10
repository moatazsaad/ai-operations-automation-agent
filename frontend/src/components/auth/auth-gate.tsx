// Decides whether to render the dashboard or the login screen. The server
// is the real authority - this only avoids rendering a dashboard whose
// every request would 401.
//
// When the server runs a public demo (PUBLIC_DEMO), a signed-out visitor
// gets a read-only guest session automatically instead of the login screen,
// unless they asked to sign in as an operator.
"use client";

import { useEffect } from "react";
import { useGuestSession, useSession, wantsOperatorSignIn } from "@/hooks/use-session";
import { LoginScreen } from "@/components/auth/login-screen";
import { LogoMark } from "@/components/brand/logo-mark";

export function AuthGate({ children }: { children: React.ReactNode }) {
  const { isLoading, isAuthenticated, guestAvailable } = useSession();
  const guest = useGuestSession();

  const startGuest = !isLoading && !isAuthenticated && guestAvailable && !wantsOperatorSignIn();
  const { mutate: startGuestSession, isIdle } = guest;

  useEffect(() => {
    if (startGuest && isIdle) startGuestSession();
  }, [startGuest, isIdle, startGuestSession]);

  if (isLoading || (startGuest && !guest.isError)) {
    return (
      <div className="flex flex-1 flex-col items-center justify-center gap-4 py-24" role="status">
        <LogoMark className="h-10 w-10" animated />
        <span className="eyebrow text-muted-foreground">Connecting to the control tower</span>
      </div>
    );
  }

  if (!isAuthenticated) {
    return <LoginScreen />;
  }

  return <>{children}</>;
}
