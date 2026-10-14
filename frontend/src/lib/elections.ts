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
