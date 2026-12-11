"use client";

import Link from "next/link";
import { useParams, usePathname } from "next/navigation";
import { useEffect, useRef, type ReactNode } from "react";

import { StatusBadge } from "@/components/elections";
import { PendingLabel } from "@/components/pending";
import { Alert, BackLink } from "@/components/ui";
import { errorMessage } from "@/lib/api";
import { STATUS_HELP, useElection } from "@/lib/elections";
import { Skeleton, TabSkeleton } from "@/components/skeletons";

export default function ElectionLayout({ children }: { children: ReactNode }) {
  const { id } = useParams<{ id: string }>();
  const pathname = usePathname();
  const election = useElection("elcom", id);
  const tabBar = useRef<HTMLElement>(null);

  // On a phone the tab bar scrolls sideways: keep the current tab in view.
  // Only the bar's own scroll position changes, never the page's.
  useEffect(() => {
    const bar = tabBar.current;
    const current = bar?.querySelector<HTMLElement>('[aria-current="page"]');
    if (bar && current) bar.scrollLeft = current.offsetLeft - (bar.clientWidth - current.clientWidth) / 2;
  }, [pathname, election.isSuccess]);

  if (election.isPending) {
    return (
      <>
        <div className="mb-6 space-y-3">
          <Skeleton className="h-4 w-24" />
          <Skeleton className="h-8 w-64 max-w-full" />
          <Skeleton className="h-4 w-80 max-w-full" />
          <Skeleton className="mt-5 h-10 w-full" />
        </div>
        <TabSkeleton />
        <div hidden>{children}</div>
      </>
    );
  }
  if (election.isError) return <Alert tone="error">{errorMessage(election.error)}</Alert>;
  const e = election.data;

  const base = `/elcom/elections/${id}`;
  const tabs = [
    { href: base, label: "Overview", help: "Where this election stands, and what to do next" },
    { href: `${base}/ballot`, label: "Ballot", help: "The positions students vote for, and the candidates for each" },
    { href: `${base}/settings`, label: "Voting rules", help: "Voting mode and which matric codes may vote" },
    {
      href: `${base}/voter-form`,
      label: e.voting_mode === "OPEN" ? "Check-in form" : "Registration",
      help:
        e.voting_mode === "OPEN"
          ? "What students enter to check in before voting"
          : "The form students fill in to register, and when registration is open",
    },
    { href: `${base}/voters`, label: "Voters", help: "Who registered, who is approved, and who has voted. Approve students here." },
    { href: `${base}/results`, label: "Results", help: "Counted after voting closes: verify, then publish" },
  ];
  const current = tabs.find((tab) => tab.href === pathname) ?? tabs[0];

  return (
    <>
      <div className="mb-3 print:hidden">
        <BackLink href="/elcom/elections">All elections</BackLink>
      </div>
      <div className="mb-6 print:hidden">
        <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
          <h1 className="font-display text-[1.75rem] leading-[1.1] font-semibold tracking-[-0.025em] text-neutral-950 sm:text-[2.125rem]">{e.title}</h1>
          <StatusBadge status={e.status} />
        </div>
        <p className="mt-1.5 max-w-2xl text-[0.9375rem] text-neutral-600 sm:text-sm">{STATUS_HELP[e.status]}</p>
      </div>
      <nav
        ref={tabBar}
        aria-label="Election sections"
        className="relative -mx-4 overflow-x-auto px-4 [scrollbar-width:none] sm:mx-0 sm:px-0 print:hidden"
      >
        <div className="flex w-max gap-1 rounded-full bg-surface p-1.5 shadow-card">
          {tabs.map((tab) => {
            const active = tab.href === current.href;
            return (
              <Link
                key={tab.href}
                href={tab.href}
                aria-current={active ? "page" : undefined}
                className={`flex min-h-10 shrink-0 items-center rounded-full px-4 text-sm font-semibold transition-colors ${
                  active ? "bg-ink text-white" : "text-neutral-600 hover:bg-neutral-950/[0.05] hover:text-neutral-950"
                }`}
              >
                <PendingLabel>{tab.label}</PendingLabel>
              </Link>
            );
          })}
        </div>
      </nav>
      <p className="mt-4 mb-6 px-1 text-sm text-neutral-500 print:hidden">{current.help}</p>
      {children}
    </>
  );
}
