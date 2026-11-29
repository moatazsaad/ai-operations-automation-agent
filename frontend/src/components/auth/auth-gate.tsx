// Decides whether to render the dashboard or the login screen. The server
// is the real authority - this only avoids rendering a dashboard whose
// every request would 401.
"use client";

import { Loader2 } from "lucide-react";
import { useSession } from "@/hooks/use-session";
import { LoginScreen } from "@/components/auth/login-screen";

export function AuthGate({ children }: { children: React.ReactNode }) {
  const { isLoading, isAuthenticated } = useSession();

  if (isLoading) {
    return (
      <div className="flex flex-1 items-center justify-center py-24">
        <Loader2 className="h-6 w-6 animate-spin text-muted-foreground" />
      </div>
    );
  }

  if (!isAuthenticated) {
    return <LoginScreen />;
  }

  return <>{children}</>;
}
