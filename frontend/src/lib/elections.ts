"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";

import { api, type ElectionDetail } from "./api";

export type Area = "elcom" | "admin";

export function electionKey(area: Area, id: string) {
  return [area, "election", id] as const;
}

export function useElection(area: Area, id: string) {
  return useQuery({
    queryKey: electionKey(area, id),
    queryFn: () => api<ElectionDetail>(`/${area}/elections/${id}`),
  });
}

/** Refresh everything that shows election data after a change. */
export function useRefreshElection(area: Area, id: string) {
  const queryClient = useQueryClient();
  return (updated?: ElectionDetail) => {
    if (updated) queryClient.setQueryData(electionKey(area, id), updated);
    queryClient.invalidateQueries({ queryKey: [area] });
  };
}

/** One plain sentence per status, for the ELCOM. */
export const STATUS_HELP: Record<string, string> = {
  DRAFT: "Draft: students cannot see it yet. Set it up, then schedule it.",
  SCHEDULED: "The ballot is locked. Voting opens automatically at the scheduled time.",
  OPEN: "Voting is in progress. Results stay hidden until voting closes.",
  CLOSED: "Voting has ended. Results are being counted.",
  RESULTS_PENDING: "Results are counted. Review and verify them, then publish.",
  RESULTS_VERIFIED: "Results are verified and ready to publish.",
  PUBLISHED: "Results are published. Archive the election when it no longer needs attention.",
  ARCHIVED: "This election is archived (read-only history).",
  CANCELLED: "This election was cancelled. Its record is kept for history.",
};
