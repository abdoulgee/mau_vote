"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";

import { api, type PublicElectionSummary } from "@/lib/api";

import { StatusBadge, VotingWindow } from "./elections";
import { Loading } from "./ui";

export function PublicElections() {
  const elections = useQuery({
    queryKey: ["public", "elections"],
    queryFn: () => api<PublicElectionSummary[]>("/public/elections"),
  });

  if (elections.isPending) return <Loading label="Loading elections…" />;
  if (elections.isError || elections.data.length === 0) {
    return <p className="text-sm text-neutral-600">No elections are currently scheduled.</p>;
  }
  return (
    <ul className="space-y-3">
      {elections.data.map((e) => (
        <li key={e.slug}>
          <Link
            href={`/e/${e.slug}`}
            className="flex flex-wrap items-center justify-between gap-3 rounded-2xl bg-white p-4 shadow-card transition hover:-translate-y-px hover:shadow-md active:bg-neutral-50"
          >
            <span className="min-w-0">
              <span className="block font-medium text-neutral-900">{e.title}</span>
              <span className="block text-sm text-neutral-600">
                {e.department_name} ({e.department_code}) · {e.management_name}
              </span>
              <span className="block text-xs text-neutral-600">
                <VotingWindow opensAt={e.opens_at} closesAt={e.closes_at} />
              </span>
            </span>
            <StatusBadge status={e.status} />
          </Link>
        </li>
      ))}
    </ul>
  );
}
