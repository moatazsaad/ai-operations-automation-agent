// TanStack Query hooks for the risk review section. Reads work for every
// role; the mutations are operator-only on the server (the UI also hides
// them for the demo role, but the server is what enforces it).
"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api";
import type { RiskReviewDetail } from "@/lib/types";

const KEYS = {
  register: ["risk-register"] as const,
  reviews: ["risk-reviews"] as const,
  review: (runId: number) => ["risk-review", runId] as const,
  audit: (runId: number) => ["risk-review-audit", runId] as const,
};

export function useRiskRegister() {
  return useQuery({ queryKey: KEYS.register, queryFn: api.getRiskRegister });
}

export function useRiskReviews() {
  return useQuery({ queryKey: KEYS.reviews, queryFn: api.listRiskReviews });
}

export function useRiskReview(runId: number | null) {
  return useQuery({
    queryKey: KEYS.review(runId ?? 0),
    queryFn: () => api.getRiskReview(runId as number),
    enabled: runId !== null,
  });
}

export function useAuditEvents(runId: number | null) {
  return useQuery({
    queryKey: KEYS.audit(runId ?? 0),
    queryFn: () => api.getAuditEvents(runId as number),
    enabled: runId !== null,
  });
}

export function useStartRiskReview() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: () => api.startRiskReview(),
    onSuccess: (run: RiskReviewDetail) => {
      // The response already is the full run - cache it rather than refetch.
      queryClient.setQueryData(KEYS.review(run.id), run);
      queryClient.invalidateQueries({ queryKey: KEYS.reviews });
      queryClient.invalidateQueries({ queryKey: KEYS.audit(run.id) });
    },
  });
}

export function useDecideAction(runId: number) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ actionId, decision, note }: { actionId: number; decision: "approve" | "reject"; note?: string }) =>
      decision === "approve" ? api.approveAction(actionId, note) : api.rejectAction(actionId, note),
    // Refetch on success *and* on failure: a 409 means someone else already
    // decided, so the card should show the real state either way.
    onSettled: () => {
      queryClient.invalidateQueries({ queryKey: KEYS.review(runId) });
      queryClient.invalidateQueries({ queryKey: KEYS.audit(runId) });
    },
  });
}
