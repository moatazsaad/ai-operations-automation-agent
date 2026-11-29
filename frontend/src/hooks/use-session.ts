// Session state for the whole dashboard. The session itself lives in an
// HttpOnly cookie the browser manages, so there is nothing to store here -
// this just asks the server who the caller is, and invalidates that answer
// after login/logout.
"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api";
import type { SessionResponse } from "@/lib/types";

export const SESSION_QUERY_KEY = ["auth", "session"] as const;

export function useSession() {
  const query = useQuery<SessionResponse>({
    queryKey: SESSION_QUERY_KEY,
    queryFn: api.getSession,
    // The cookie can expire while the tab is open; re-check on refocus so
    // the login screen appears instead of every request failing.
    refetchOnWindowFocus: true,
    retry: false,
  });

  return {
    isLoading: query.isLoading,
    // A network/server failure shouldn't read as "logged in".
    isAuthenticated: query.data?.authenticated === true,
    username: query.data?.username ?? null,
    role: query.data?.role ?? null,
    isOperator: query.data?.role === "operator",
    isError: query.isError,
  };
}

export function useLogin() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({ username, password }: { username: string; password: string }) =>
      api.login(username, password),
    onSuccess: (session) => {
      queryClient.setQueryData(SESSION_QUERY_KEY, session);
    },
  });
}

export function useLogout() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: () => api.logout(),
    onSuccess: () => {
      // Drop every cached metric too - the next user shouldn't see the
      // previous session's data sitting in the cache.
      queryClient.clear();
      queryClient.setQueryData(SESSION_QUERY_KEY, {
        authenticated: false,
        username: null,
        role: null,
      });
    },
  });
}
