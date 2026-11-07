"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";

import { api, type PublicElectionSummary } from "@/lib/api";

import { buttonClass } from "./button-class";
import { StatusBadge, VotingWindow } from "./elections";
import { DepartmentMark, EmptyArt } from "./illustrations";
import { Loading } from "./ui";

export function PublicElections() {
  const elections = useQuery({
    queryKey: ["public", "elections"],
    queryFn: () => api<PublicElectionSummary[]>("/public/elections"),
  });

  if (elections.isPending) return <Loading label="Loading elections…" />;
  if (elections.isError || elections.data.length === 0) {
    return (
      <div className="flex flex-col items-center rounded-2xl bg-white px-6 py-8 text-center shadow-card">
        <EmptyArt />
        <p className="mt-2 font-medium text-neutral-900">No elections right now</p>
        <p className="mt-1 text-sm text-neutral-600">When your ELCOM schedules an election, it appears here.</p>
      </div>
    );
  }
  return (
    <ul className="grid gap-3 sm:grid-cols-2">
      {elections.data.map((e) => {
        const action = nextAction(e);
        return (
          <li key={e.slug} className="flex flex-col rounded-2xl bg-white p-4 shadow-card">
            <div className="flex gap-3">
              <DepartmentMark code={e.department_code} />
              <div className="min-w-0 flex-1">
                <Link href={`/e/${e.slug}`} className="block font-semibold text-neutral-950 hover:underline">
                  {e.title}
                </Link>
                <p className="truncate text-sm text-neutral-600">
                  {e.department_name} · {e.management_name}
                </p>
              </div>
            </div>
            <p className="mt-3 text-xs text-neutral-600">
              <VotingWindow opensAt={e.opens_at} closesAt={e.closes_at} />
            </p>
            <div className="mt-3 flex items-center justify-between gap-3 border-t border-neutral-100 pt-3">
              <StatusBadge status={e.status} />
              <Link href={action.href} className={buttonClass(action.primary ? "primary" : "secondary", "min-h-10")}>
                {action.label}
              </Link>
            </div>
          </li>
        );
      })}
    </ul>
  );
}

/** The one thing a student most likely wants to do next with this election. */
function nextAction(e: PublicElectionSummary): { label: string; href: string; primary: boolean } {
  const base = `/e/${e.slug}`;
  if (e.status === "OPEN") return { label: "Vote now", href: `${base}/vote`, primary: true };
  if (e.status === "PUBLISHED" || e.status === "ARCHIVED") return { label: "See results", href: `${base}/results`, primary: false };
  if (e.status === "SCHEDULED" && e.voting_mode === "REGISTRY") return { label: "Register", href: `${base}/register`, primary: true };
  return { label: "View", href: base, primary: false };
}
