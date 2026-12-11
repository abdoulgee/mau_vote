"use client";

import Link from "next/link";

import type { HistoryItem } from "@/lib/api";
import { formatDateTime } from "@/lib/format";

import { StatusBadge } from "./elections";
import { EmptyState } from "./ui";

export function HistoryList({ items, hrefFor }: { items: HistoryItem[]; hrefFor: (item: HistoryItem) => string }) {
  if (items.length === 0) return <EmptyState title="No past elections yet" text="Elections appear here once their results are counted." />;
  return (
    <ol className="space-y-3">
      {items.map((item) => (
        <li key={item.election_id} className="rounded-3xl bg-surface p-4 shadow-card sm:p-5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <Link href={hrefFor(item)} className="text-base font-medium text-neutral-950 hover:text-brand-700">
              {item.title}
            </Link>
            <StatusBadge status={item.status} />
          </div>
          <p className="mt-1 text-[0.8125rem] tabular-nums text-neutral-600">
            {item.year}
            {item.total_ballots !== null && ` · ${item.total_ballots} ballots`}
            {item.turnout_percent !== null && ` · ${item.turnout_percent}% turnout`}
            {item.published_at && ` · published ${formatDateTime(item.published_at)}`}
          </p>
          {item.winners.length > 0 && (
            <dl className="mt-4 grid gap-x-4 gap-y-2 border-t border-neutral-950/[0.06] pt-4 text-sm sm:grid-cols-[12rem_1fr]">
              {item.winners.map((w) => (
                <div key={w.position} className="contents">
                  <dt className="text-neutral-600">{w.position}</dt>
                  <dd className="-mt-1.5 text-neutral-950 sm:mt-0">{w.tie ? "Tie (no winner declared)" : w.winners.join(", ") || "Not elected"}</dd>
                </div>
              ))}
            </dl>
          )}
        </li>
      ))}
    </ol>
  );
}
