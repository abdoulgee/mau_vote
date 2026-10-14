"use client";

import Link from "next/link";
import { useParams, usePathname } from "next/navigation";
import type { ReactNode } from "react";

import { StatusBadge } from "@/components/elections";
import { Alert, Loading } from "@/components/ui";
import { errorMessage } from "@/lib/api";
import { useElection } from "@/lib/elections";

export default function ElectionLayout({ children }: { children: ReactNode }) {
  const { id } = useParams<{ id: string }>();
  const pathname = usePathname();
  const election = useElection("elcom", id);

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
      <Link href="/elcom/elections" className="text-sm text-emerald-700 hover:underline print:hidden">
        ← All elections
      </Link>
      <div className="mt-1 mb-4 flex flex-wrap items-center gap-3 print:hidden">
        <h1 className="text-2xl font-semibold tracking-tight text-slate-900">{e.title}</h1>
        <StatusBadge status={e.status} />
      </div>
      <nav aria-label="Election sections" className="mb-6 flex gap-1 overflow-x-auto border-b border-slate-200 print:hidden">
        {tabs.map((tab) => {
          const active = pathname === tab.href;
          return (
            <Link
              key={tab.href}
              href={tab.href}
              aria-current={active ? "page" : undefined}
              className={
                active
                  ? "-mb-px shrink-0 border-b-2 border-emerald-700 px-3 py-2 text-sm font-medium text-emerald-800"
                  : "shrink-0 px-3 py-2 text-sm text-slate-600 hover:text-slate-900"
              }
            >
              {tab.label}
            </Link>
          );
        })}
      </nav>
      {children}
    </>
  );
}
