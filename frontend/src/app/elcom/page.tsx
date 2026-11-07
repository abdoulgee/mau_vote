"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";

import { StatusBadge, VotingWindow } from "@/components/elections";
import { DepartmentMark } from "@/components/illustrations";
import { Alert, Card, Greeting, QuickAction, SectionHeader, SummaryCard } from "@/components/ui";
import { api, errorMessage, type ElcomDashboardOut } from "@/lib/api";
import { formatRelative } from "@/lib/format";
import { DashboardSkeleton } from "@/components/skeletons";

export default function ElcomOverviewPage() {
  const dashboard = useQuery({
    queryKey: ["elcom", "dashboard"],
    queryFn: () => api<ElcomDashboardOut>("/elcom/dashboard"),
  });

  if (dashboard.isPending) return <DashboardSkeleton />;
  if (dashboard.isError) return <Alert tone="error">{errorMessage(dashboard.error)}</Alert>;
  const { department, account, current_election: current } = dashboard.data;

  return (
    <>
      <Greeting
        name={`${department.management_name} ELCOM`}
        subtitle={department.name}
        badge={<DepartmentMark code={department.code} className="size-14" />}
      />

      {current ? (
        <SummaryCard
          title={current.title}
          subtitle={<VotingWindow opensAt={current.opens_at} closesAt={current.closes_at} />}
          href={`/elcom/elections/${current.id}`}
          linkLabel={`Open ${current.title}`}
        >
          <div className="mb-4">
            <StatusBadge status={current.status} />
          </div>
          <dl className="grid grid-cols-2 gap-2 sm:grid-cols-4">
            <DarkStat label="Positions" value={current.positions_count} />
            <DarkStat label="Candidates" value={current.candidates_count} />
            <DarkStat label={current.voting_mode === "OPEN" ? "Voted" : "Voters"} value={current.voters_count} />
            <DarkStat label="Votes" value={current.votes_count} />
          </dl>
        </SummaryCard>
      ) : (
        <SummaryCard title="No election yet" subtitle="Create your department's first election." href="/elcom/elections" linkLabel="Elections" />
      )}

      <nav aria-label="Quick actions" className="mt-4 grid grid-cols-4 gap-2 sm:gap-3">
        <QuickAction href="/elcom/elections" icon="ballot" label="Elections" />
        <QuickAction href={current ? `/elcom/elections/${current.id}/voters` : "/elcom/elections"} icon="people" label="Voters" />
        <QuickAction href={current ? `/elcom/elections/${current.id}/results` : "/elcom/elections"} icon="chart" label="Results" />
        <QuickAction href="/elcom/history" icon="clock" label="History" />
      </nav>

      <div className="mt-8 grid gap-6 lg:grid-cols-2">
        <section>
          <SectionHeader title="Department" />
          <Card>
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
        </section>
        <section>
          <SectionHeader title="This account" />
          <Card>
            <p className="text-sm text-neutral-600">
              Signed in as <strong className="font-mono text-neutral-900">{account.username}</strong>. Last sign-in{" "}
              {formatRelative(account.last_login_at)}. This login is shared by your committee: change the password whenever committee
              members hand over.
            </p>
            <Link href="/elcom/elections" className="mt-3 inline-block text-sm font-medium text-brand-500 hover:underline">
              Manage elections
            </Link>
          </Card>
        </section>
      </div>
    </>
  );
}

function DarkStat({ label, value }: { label: string; value: number | string }) {
  return (
    <div className="rounded-2xl bg-white/[0.06] px-3 py-2.5">
      <dt className="truncate text-[0.7rem] text-neutral-400">{label}</dt>
      <dd className="text-xl font-semibold tabular-nums">{value}</dd>
    </div>
  );
}
