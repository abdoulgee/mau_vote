"use client";

import Link from "next/link";
import { useParams, usePathname } from "next/navigation";
import { useEffect, useRef, type ReactNode } from "react";

import { StatusBadge } from "@/components/elections";
import { PendingLabel } from "@/components/pending";
import { Alert } from "@/components/ui";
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
        <div className="mb-5 space-y-3">
          <Skeleton className="h-4 w-24" />
          <Skeleton className="h-8 w-64 max-w-full" />
          <Skeleton className="h-12 w-full rounded-2xl" />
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
    { href: base, label: "Overview", help: "Where this election stands, and what to do next." },
    { href: `${base}/ballot`, label: "Ballot", help: "The positions students vote for, and the candidates for each." },
    { href: `${base}/settings`, label: "Voting rules", help: "Voting mode, when voting opens and closes, and which matric numbers may vote." },
    {
      href: `${base}/voter-form`,
      label: e.voting_mode === "OPEN" ? "Check-in form" : "Registration",
      help:
        e.voting_mode === "OPEN"
          ? "What students enter to check in before voting."
          : "The form students fill in to register, and when registration is open.",
    },
    { href: `${base}/voters`, label: "Voters", help: "Who registered, who is approved, and who has voted. Approve students here." },
    { href: `${base}/results`, label: "Results", help: "Counted after voting closes: verify, then publish." },
  ];
  const current = tabs.find((tab) => tab.href === pathname) ?? tabs[0];

  return (
    <>
      <Link href="/elcom/elections" className="text-sm text-brand-500 hover:underline print:hidden">
        ← All elections
      </Link>
      <div className="mt-2 mb-4 print:hidden">
        <div className="flex flex-wrap items-center gap-2">
          <h1 className="text-2xl font-semibold tracking-tight text-neutral-950">{e.title}</h1>
          <StatusBadge status={e.status} />
        </div>
        <p className="mt-1 text-sm text-neutral-600">{STATUS_HELP[e.status]}</p>
      </div>
      <nav
        ref={tabBar}
        aria-label="Election sections"
        className="relative -mx-4 overflow-x-auto px-4 [scrollbar-width:none] [mask-image:linear-gradient(to_right,black_85%,transparent)] sm:mx-0 sm:px-0 sm:[mask-image:none] print:hidden"
      >
        <div className="flex w-max gap-1 rounded-2xl bg-white p-1 shadow-card">
          {tabs.map((tab) => {
            const active = tab.href === current.href;
            return (
              <Link
                key={tab.href}
                href={tab.href}
                aria-current={active ? "page" : undefined}
                className={`flex min-h-10 shrink-0 items-center rounded-xl px-3.5 text-sm transition-colors ${
                  active ? "bg-neutral-900 font-medium text-white" : "text-neutral-700 hover:bg-neutral-100"
                }`}
              >
                <PendingLabel>{tab.label}</PendingLabel>
              </Link>
            );
          })}
        </div>
      </nav>
      <p className="mt-3 mb-5 text-sm text-neutral-600 sm:mb-6 print:hidden">{current.help}</p>
      {children}
    </>
  );
}
