"use client";

import Link from "next/link";

import type { HistoryItem } from "@/lib/api";
import { formatDateTime } from "@/lib/format";

import { StatusBadge } from "./elections";

export function HistoryList({ items, hrefFor }: { items: HistoryItem[]; hrefFor: (item: HistoryItem) => string }) {
  if (items.length === 0) return <p className="text-sm text-neutral-600">No past elections yet.</p>;
  return (
    <ol className="space-y-4">
      {items.map((item) => (
        <li key={item.election_id} className="rounded-xl bg-white p-5 ring-1 ring-neutral-300/70">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <Link href={hrefFor(item)} className="text-base font-semibold text-neutral-900 hover:underline">
              {item.title}
            </Link>
            <StatusBadge status={item.status} />
          </div>
          <p className="mt-1 text-sm text-neutral-600">
            {item.year}
            {item.total_ballots !== null && ` · ${item.total_ballots} ballots`}
            {item.turnout_percent !== null && ` · ${item.turnout_percent}% turnout`}
            {item.published_at && ` · published ${formatDateTime(item.published_at)}`}
          </p>
          {item.winners.length > 0 && (
            <dl className="mt-3 grid gap-x-4 gap-y-1 text-sm sm:grid-cols-[12rem_1fr]">
              {item.winners.map((w) => (
                <div key={w.position} className="contents">
                  <dt className="text-neutral-600">{w.position}</dt>
                  <dd className="text-neutral-900">{w.tie ? "Tie (no winner declared)" : w.winners.join(", ") || "Not elected"}</dd>
                </div>
              ))}
            </dl>
          )}
        </li>
      ))}
    </ol>
  );
}
