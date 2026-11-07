"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";

import { StatusBadge, VotingWindow } from "@/components/elections";
import { Alert, Card, Loading, PageHeader } from "@/components/ui";
import { api, errorMessage, type ElcomDashboardOut } from "@/lib/api";
import { formatRelative } from "@/lib/format";

export default function ElcomOverviewPage() {
  const dashboard = useQuery({
    queryKey: ["elcom", "dashboard"],
    queryFn: () => api<ElcomDashboardOut>("/elcom/dashboard"),
  });

  if (dashboard.isPending) return <Loading />;
  if (dashboard.isError) return <Alert tone="error">{errorMessage(dashboard.error)}</Alert>;
  const { department, account, current_election: current } = dashboard.data;

  return (
    <>
      <PageHeader
        title={`${department.management_name} — ELCOM Portal`}
        description={`${department.name} (${department.code})`}
      />
      <div className="grid gap-6 lg:grid-cols-2">
        <Card title="Department">
          <dl className="grid grid-cols-2 gap-x-4 gap-y-3 text-sm">
            <dt className="text-neutral-600">Department</dt>
            <dd className="text-neutral-900">{department.name}</dd>
            <dt className="text-neutral-600">Code</dt>
            <dd className="font-semibold text-neutral-900">{department.code}</dd>
            <dt className="text-neutral-600">Management (ELCOM)</dt>
            <dd className="text-neutral-900">{department.management_name}</dd>
            <dt className="text-neutral-600">Accepted matric numbers</dt>
            <dd className="text-neutral-900">
              Must start with <span className="font-mono">{department.code}/</span>, e.g.{" "}
              <span className="font-mono">{department.code}/23U/2032</span>
            </dd>
          </dl>
        </Card>
        <Card
          title="Current election"
          actions={
            <Link href="/elcom/elections" className="text-sm font-medium text-brand-700 hover:underline">
              All elections
            </Link>
          }
        >
          {current ? (
            <div className="space-y-2 text-sm">
              <div className="flex flex-wrap items-center gap-2">
                <Link href={`/elcom/elections/${current.id}`} className="text-base font-semibold hover:underline">
                  {current.title}
                </Link>
                <StatusBadge status={current.status} />
              </div>
              <p className="text-neutral-600">
                <VotingWindow opensAt={current.opens_at} closesAt={current.closes_at} />
              </p>
              <dl className="grid grid-cols-2 gap-3 pt-2 sm:grid-cols-4">
                <MiniStat label="Positions" value={current.positions_count} />
                <MiniStat label="Candidates" value={current.candidates_count} />
                <MiniStat label={current.voting_mode === "OPEN" ? "Voted" : "Eligible voters"} value={current.voters_count} />
                <MiniStat label="Votes" value={current.votes_count} />
              </dl>
            </div>
          ) : (
            <p className="text-sm text-neutral-600">
              No elections yet.{" "}
              <Link href="/elcom/elections" className="font-medium text-brand-700 hover:underline">
                Create your first election
              </Link>
              .
            </p>
          )}
        </Card>
        <Card title="This account">
          <p className="text-sm text-neutral-600">
            Signed in as <strong className="font-mono text-neutral-900">{account.username}</strong>. Last
            sign-in {formatRelative(account.last_login_at)}. This login is shared by your committee: change
            the password whenever committee members hand over.
          </p>
        </Card>
      </div>
    </>
  );
}

function MiniStat({ label, value }: { label: string; value: number | string }) {
  return (
    <div>
      <dt className="text-xs text-neutral-600">{label}</dt>
      <dd className="text-lg font-semibold tabular-nums text-neutral-900">{value}</dd>
    </div>
  );
}
