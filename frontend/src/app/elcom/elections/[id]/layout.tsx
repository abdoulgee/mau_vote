"use client";

import Link from "next/link";
import { useParams, usePathname } from "next/navigation";
import { useEffect, useRef, type ReactNode } from "react";

import { StatusBadge } from "@/components/elections";
import { Alert, Loading } from "@/components/ui";
import { errorMessage } from "@/lib/api";
import { useElection } from "@/lib/elections";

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
        <Loading />
        <div hidden>{children}</div>
      </>
    );
  }
  if (election.isError) return <Alert tone="error">{errorMessage(election.error)}</Alert>;
  const e = election.data;

  const tabs = [
    { href: `/elcom/elections/${id}`, label: "Overview" },
    { href: `/elcom/elections/${id}/ballot`, label: "Positions & candidates" },
    { href: `/elcom/elections/${id}/settings`, label: "Settings" },
    { href: `/elcom/elections/${id}/voter-form`, label: "Voter form" },
    { href: `/elcom/elections/${id}/voters`, label: "Voters" },
    { href: `/elcom/elections/${id}/results`, label: "Results" },
  ];

  return (
    <>
      <Link href="/elcom/elections" className="text-sm text-brand-700 hover:underline print:hidden">
        ← All elections
      </Link>
      <div className="mt-1 mb-4 flex flex-wrap items-center gap-3 print:hidden">
        <h1 className="text-2xl font-semibold tracking-tight text-neutral-900">{e.title}</h1>
        <StatusBadge status={e.status} />
      </div>
      <nav
        ref={tabBar}
        aria-label="Election sections"
        className="relative -mx-4 mb-5 overflow-x-auto px-4 [scrollbar-width:none] [mask-image:linear-gradient(to_right,black_85%,transparent)] sm:mx-0 sm:mb-6 sm:px-0 sm:[mask-image:none] print:hidden"
      >
        <div className="flex w-max gap-1 border-b border-neutral-300 sm:w-auto">
          {tabs.map((tab) => {
            const active = pathname === tab.href;
            return (
              <Link
                key={tab.href}
                href={tab.href}
                aria-current={active ? "page" : undefined}
                className={
                  active
                    ? "-mb-px flex min-h-11 shrink-0 items-center border-b-2 border-neutral-950 px-3 text-sm font-semibold text-neutral-950"
                    : "flex min-h-11 shrink-0 items-center px-3 text-sm text-neutral-600 hover:text-neutral-950"
                }
              >
                {tab.label}
              </Link>
            );
          })}
        </div>
      </nav>
      {children}
    </>
  );
}
