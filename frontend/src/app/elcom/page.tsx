"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";

import { StatusLabel, VotingWindow } from "@/components/elections";
import { Icon } from "@/components/icons";
import { Alert, Card, DetailList, EmptyState, PageHeader, buttonClass } from "@/components/ui";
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
      <PageHeader title="Overview" description={`${department.management_name} ELCOM · ${department.name}`} />

      {current ? (
        // The election that matters now: the electric-blue card (PingPoll).
        <section className="rounded-[32px] bg-brand-500 p-5 text-white sm:p-7">
          <div className="flex items-start justify-between gap-4">
            <div className="min-w-0">
              <span className="inline-flex rounded-full bg-white px-2.5 py-1 text-xs leading-none font-semibold text-ink">
                <StatusLabel status={current.status} />
              </span>
              <h2 className="mt-5 font-display text-[1.625rem] leading-[1.1] font-semibold tracking-[-0.03em] sm:text-[2rem]">{current.title}</h2>
              <p className="mt-2 text-sm font-medium tabular-nums text-white/75">
                <VotingWindow opensAt={current.opens_at} closesAt={current.closes_at} />
              </p>
            </div>
            <Link
              href={`/elcom/elections/${current.id}`}
              aria-label={`Open ${current.title}`}
              className="grid size-12 shrink-0 place-items-center rounded-full bg-white text-ink transition-transform active:scale-95"
            >
              <Icon name="arrow" className="size-5" />
            </Link>
          </div>
          {current.voting_mode !== "OPEN" && current.voters_count > 0 && (
            <div className="mt-6">
              <div className="flex h-12 items-center rounded-full bg-white/15">
                <div
                  className="flex h-full items-center rounded-full bg-volt px-4 text-sm font-semibold whitespace-nowrap text-ink"
                  style={{ width: `max(7.5rem, ${Math.min(100, (current.votes_count / current.voters_count) * 100)}%)` }}
                >
                  {Math.round((current.votes_count / current.voters_count) * 100)}% voted
                </div>
                <span className="ml-auto pr-4 pl-3 text-xs font-semibold tabular-nums text-white/80">
                  {current.votes_count} of {current.voters_count}
                </span>
              </div>
            </div>
          )}
          <dl className="mt-3 grid grid-cols-2 gap-2 sm:grid-cols-4">
            <Figure label="Positions" value={current.positions_count} />
            <Figure label="Candidates" value={current.candidates_count} />
            <Figure label={current.voting_mode === "OPEN" ? "Voted" : "Voters"} value={current.voters_count} />
            <Figure label="Votes" value={current.votes_count} />
          </dl>
          <nav aria-label="Election shortcuts" className="mt-5 flex flex-wrap gap-2">
            <Shortcut href={`/elcom/elections/${current.id}/ballot`} label="Ballot" />
            <Shortcut href={`/elcom/elections/${current.id}/voters`} label="Voters" />
            <Shortcut href={`/elcom/elections/${current.id}/results`} label="Results" />
          </nav>
        </section>
      ) : (
        <section className="rounded-[28px] bg-surface shadow-card">
          <EmptyState title="No election yet" text="Create your department's first election. Students see nothing until you schedule it.">
            <Link href="/elcom/elections" className={buttonClass("primary")}>
              Go to elections
            </Link>
          </EmptyState>
        </section>
      )}

      <div className="mt-6 grid gap-6 lg:grid-cols-[3fr_2fr]">
        <Card title="Department">
          <DetailList
            items={[
              { label: "Department", value: department.name },
              { label: "Code", value: <span className="font-mono">{department.code}</span> },
              { label: "Management (ELCOM)", value: department.management_name },
              {
                label: "Accepted matric numbers",
                value: (
                  <>
                    Must start with <span className="font-mono">{department.code}/</span>, for example{" "}
                    <span className="font-mono">{department.code}/23U/1234</span>
                  </>
                ),
              },
            ]}
          />
        </Card>
        <Card title="This account">
          <p className="text-sm text-neutral-600">
            Signed in as <span className="font-mono text-neutral-950">{account.username}</span>. Last sign-in{" "}
            {formatRelative(account.last_login_at)}.
          </p>
          <p className="mt-3 text-sm text-neutral-600">
            This login is shared by your committee: change the password whenever committee members hand over.
          </p>
          <Link href="/elcom/profile" className={buttonClass("secondary", "mt-5")}>
            Profile & security
          </Link>
        </Card>
      </div>
    </>
  );
}

function Figure({ label, value }: { label: string; value: number | string }) {
  return (
    <div className="rounded-3xl bg-white/12 px-4 py-3.5">
      <dt className="text-xs font-medium text-white/70">{label}</dt>
      <dd className="mt-1 font-display text-2xl leading-none font-semibold tabular-nums">{value}</dd>
    </div>
  );
}

function Shortcut({ href, label }: { href: string; label: string }) {
  return (
    <Link
      href={href}
      className="inline-flex min-h-10 items-center gap-1.5 rounded-full bg-ink px-4 text-sm font-semibold text-white transition-colors hover:bg-neutral-800"
    >
      {label}
      <Icon name="chevron" className="size-4 text-white/60" />
    </Link>
  );
}
