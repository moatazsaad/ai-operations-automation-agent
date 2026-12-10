// Decides whether to render the dashboard or the login screen. The server
// is the real authority - this only avoids rendering a dashboard whose
// every request would 401.
"use client";

import { useSession } from "@/hooks/use-session";
import { LoginScreen } from "@/components/auth/login-screen";
import { LogoMark } from "@/components/brand/logo-mark";

export function AuthGate({ children }: { children: React.ReactNode }) {
  const { isLoading, isAuthenticated } = useSession();

  if (isLoading) {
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
