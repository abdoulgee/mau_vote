"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";

import { api, type PublicElectionSummary } from "@/lib/api";

import { buttonClass } from "./button-class";
import { StatusBadge, VotingWindow } from "./elections";
import { Icon } from "./icons";
import { EmptyArt } from "./illustrations";
import { Loading } from "./ui";

export function PublicElections() {
  const elections = useQuery({
    queryKey: ["public", "elections"],
    queryFn: () => api<PublicElectionSummary[]>("/public/elections"),
  });

  if (elections.isPending) return <Loading label="Loading elections…" />;
  if (elections.isError || elections.data.length === 0) {
    return (
      <div className="flex flex-col items-center rounded-[28px] bg-surface px-6 py-12 text-center shadow-card">
        <EmptyArt className="h-20" />
        <p className="mt-4 font-display font-semibold text-neutral-950">No elections right now</p>
        <p className="mt-1 text-sm text-neutral-600">When your ELCOM schedules an election, it appears here</p>
      </div>
    );
  }
  return (
    <ul className="grid gap-4 md:grid-cols-2">
      {elections.data.map((e) => {
        const action = nextAction(e);
        // Open elections are the electric-blue card (PingPoll); the rest stay quiet.
        const live = e.status === "OPEN";
        return (
          <li
            key={e.slug}
            className={`flex flex-col rounded-[28px] p-5 sm:p-6 ${live ? "bg-brand-500 text-white" : "bg-surface text-neutral-950 shadow-card"}`}
          >
            <div className="flex items-center justify-between gap-3">
              <span
                className={`inline-flex items-center gap-2 rounded-full py-1 pr-3 pl-1 text-xs font-semibold ${live ? "bg-white/15" : "bg-neutral-950/[0.06]"}`}
              >
                <span className={`grid h-6 min-w-6 place-items-center rounded-full px-1.5 font-display text-[0.625rem] ${live ? "bg-volt text-ink" : "bg-brand-500 text-white"}`}>
                  {e.department_code}
                </span>
                {e.management_name}
              </span>
              {live ? (
                <span className="inline-flex items-center gap-1.5 rounded-full bg-volt px-2.5 py-1 text-xs leading-none font-semibold text-ink">
                  <span className="size-1.5 rounded-full bg-ink" />
                  Voting open
                </span>
              ) : (
                <StatusBadge status={e.status} />
              )}
            </div>
            <Link
              href={`/e/${e.slug}`}
              className="mt-5 block font-display text-[1.375rem] leading-tight font-semibold tracking-[-0.02em] hover:underline hover:underline-offset-4"
            >
              {e.title}
            </Link>
            <p className={`mt-1 text-sm ${live ? "text-white/75" : "text-neutral-600"}`}>{e.department_name}</p>
            <p className={`mt-4 flex items-center gap-2 text-[0.8125rem] font-medium tabular-nums ${live ? "text-white/75" : "text-neutral-500"}`}>
              <Icon name="clock" className="size-4" />
              <VotingWindow opensAt={e.opens_at} closesAt={e.closes_at} />
            </p>
            <Link
              href={action.href}
              className={buttonClass(live ? "light" : action.primary ? "primary" : "secondary", "mt-6 w-full")}
            >
              {action.label}
            </Link>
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
