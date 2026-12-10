// Session state for the whole dashboard. The session itself lives in an
// HttpOnly cookie the browser manages, so there is nothing to store here -
// this just asks the server who the caller is, and invalidates that answer
// after login/logout.
"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api";
import type { SessionResponse } from "@/lib/types";

export const SESSION_QUERY_KEY = ["auth", "session"] as const;

// Set when a guest chooses "Sign in", so the gate shows the login screen
// instead of starting another guest session. Per tab, cleared on close.
const OPERATOR_SIGN_IN_KEY = "aiops:operator-sign-in";

export function wantsOperatorSignIn(): boolean {
  return typeof window !== "undefined" && window.sessionStorage.getItem(OPERATOR_SIGN_IN_KEY) === "1";
}

export function setWantsOperatorSignIn(value: boolean) {
  if (value) window.sessionStorage.setItem(OPERATOR_SIGN_IN_KEY, "1");
  else window.sessionStorage.removeItem(OPERATOR_SIGN_IN_KEY);
}

export function useSession() {
  const query = useQuery<SessionResponse>({
    queryKey: SESSION_QUERY_KEY,
    queryFn: api.getSession,
    // The cookie can expire while the tab is open; re-check on refocus so
    // the login screen appears instead of every request failing.
    refetchOnWindowFocus: true,
    retry: false,
    // After a failed check, a component that mounts later must not fetch
    // again by itself. Otherwise the gate swaps screens on every attempt,
    // each swap mounts a new watcher, and the requests never stop.
    retryOnMount: false,
  });

  return {
    isLoading: query.isLoading,
    // A network/server failure shouldn't read as "logged in".
    isAuthenticated: query.data?.authenticated === true,
    username: query.data?.username ?? null,
    role: query.data?.role ?? null,
    isOperator: query.data?.role === "operator",
    isGuest: query.data?.guest === true,
    canGenerateReports: query.data?.can_generate_reports === true,
    guestAvailable: query.data?.guest_available === true,
    isError: query.isError,
    error: query.error,
    retry: query.refetch,
    isRetrying: query.isFetching,
  };
}

export function useLogin() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({ username, password }: { username: string; password: string }) =>
      api.login(username, password),
    onSuccess: (session) => {
      setWantsOperatorSignIn(false);
      queryClient.setQueryData(SESSION_QUERY_KEY, session);
    },
  });
}

export function useGuestSession() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: () => api.startGuestSession(),
    onSuccess: (session) => {
      setWantsOperatorSignIn(false);
      queryClient.setQueryData(SESSION_QUERY_KEY, session);
    },
  });
}

export function useLogout() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: () => api.logout(),
    onSuccess: (session) => {
      // Drop every cached metric too - the next user shouldn't see the
      // previous session's data sitting in the cache. The session query is
      // kept and overwritten instead: clear() would detach it from the
      // components watching it, and they'd keep showing the old session.
      queryClient.removeQueries({ predicate: (query) => query.queryKey[0] !== SESSION_QUERY_KEY[0] });
      queryClient.setQueryData(SESSION_QUERY_KEY, {
        authenticated: false,
        username: null,
        role: null,
        guest_available: session.guest_available === true,
      } satisfies SessionResponse);
    },
  });
}
