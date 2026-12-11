"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";

import { AccountBadge } from "@/components/account-badge";
import { StatusLabel, VotingWindow } from "@/components/elections";
import { DepartmentMark } from "@/components/illustrations";
import { Alert, Card, Loading, PageHeader, Stat, StatGroup, buttonClass } from "@/components/ui";
import { api, errorMessage, type AdminDashboardOut, type DepartmentOut, type Page } from "@/lib/api";
import { formatRelative, humanizeAction } from "@/lib/format";
import { DashboardSkeleton } from "@/components/skeletons";

export default function AdminDashboardPage() {
  const dashboard = useQuery({
    queryKey: ["admin", "dashboard"],
    queryFn: () => api<AdminDashboardOut>("/admin/dashboard"),
  });
  const departments = useQuery({
    queryKey: ["admin", "departments", { page: 1, q: "" }],
    queryFn: () => api<Page<DepartmentOut>>("/admin/departments", { query: { page_size: 100 } }),
  });

  if (dashboard.isPending) return <DashboardSkeleton />;
  if (dashboard.isError) return <Alert tone="error">{errorMessage(dashboard.error)}</Alert>;
  const d = dashboard.data;

  const inProgress = d.elections_in_progress;
  return (
    <>
      <PageHeader title="Dashboard" description="Elections, department accounts and recent activity across MAU VOTE" />

      <section className="rounded-[32px] bg-brand-500 p-2 text-white">
        <header className="flex items-start justify-between gap-4 px-4 pt-4 pb-2 sm:px-5 sm:pt-5">
          <div>
            <h2 className="font-display text-[1.375rem] leading-tight font-semibold tracking-[-0.02em] sm:text-2xl">
              <span className="tabular-nums">{inProgress.length}</span> {inProgress.length === 1 ? "election" : "elections"} in progress
            </h2>
            <p className="mt-1 text-sm text-white/75">
              Scheduled, open or awaiting results · <span className="tabular-nums">{d.elections_total}</span> in total
            </p>
          </div>
          <Link href="/admin/elections" className={buttonClass("light", "min-h-10 shrink-0 px-4 sm:min-h-10")}>
            All elections
          </Link>
        </header>
        {inProgress.length > 0 ? (
          <ul className="mt-2 space-y-1.5">
            {inProgress.map((e) => (
              <li key={e.id}>
                <Link
                  href={`/admin/elections/${e.id}`}
                  className="flex items-center justify-between gap-3 rounded-3xl bg-white/12 px-3 py-3 transition-colors hover:bg-white/20 sm:px-4"
                >
                  <span className="flex min-w-0 items-center gap-3">
                    <span className="grid size-10 shrink-0 place-items-center rounded-full bg-volt font-display text-[0.625rem] font-semibold text-ink">
                      {e.department_code}
                    </span>
                    <span className="min-w-0">
                      <span className="block truncate font-semibold">{e.title}</span>
                      <span className="block truncate text-[0.8125rem] tabular-nums text-white/70">
                        <VotingWindow opensAt={e.opens_at} closesAt={e.closes_at} />
                      </span>
                    </span>
                  </span>
                  <span className="shrink-0 rounded-full bg-white px-2.5 py-1 text-xs leading-none font-semibold text-ink">
                    <StatusLabel status={e.status} />
                  </span>
                </Link>
              </li>
            ))}
          </ul>
        ) : (
          <p className="mx-2 mb-2 rounded-3xl bg-white/12 px-4 py-4 text-sm text-white/80">Nothing is running right now</p>
        )}
      </section>

      <h2 className="mt-10 mb-4 font-display text-lg font-semibold tracking-[-0.01em] text-neutral-950">Accounts</h2>
      <StatGroup>
        <Stat label="Departments" value={d.departments_total} hint={`${d.departments_active} active`} tone="volt" />
        <Stat label="Awaiting setup" value={d.accounts_pending_setup} />
        <Stat label="Disabled" value={d.accounts_disabled} />
        <Stat label="Locked" value={d.accounts_locked} hint="Unlock automatically" />
      </StatGroup>

      <div className="mt-8 grid gap-6 xl:grid-cols-2">
        <Card
          title="Departments"
          actions={
            <Link href="/admin/departments" className="inline-flex min-h-8 items-center text-sm font-medium text-brand-600 hover:text-brand-800">
              Manage
            </Link>
          }
        >
          {departments.isPending ? (
            <Loading />
          ) : departments.isError ? (
            <Alert tone="error">{errorMessage(departments.error)}</Alert>
          ) : departments.data.items.length === 0 ? (
            <p className="text-sm text-neutral-600">
              No departments yet.{" "}
              <Link href="/admin/departments" className="font-medium text-brand-600 hover:text-brand-800">
                Create the first one
              </Link>
            </p>
          ) : (
            <ul className="-my-2 divide-y divide-neutral-950/[0.06]">
              {departments.data.items.map((dept) => (
                <li key={dept.id}>
                  <Link href={`/admin/departments/${dept.id}`} className="group flex items-center justify-between gap-3 py-3">
                    <span className="flex min-w-0 items-center gap-3">
                      <DepartmentMark code={dept.code} className="size-10" />
                      <span className="min-w-0">
                        <span className="block truncate font-medium text-neutral-950 group-hover:text-brand-700">{dept.name}</span>
                        <span className="block truncate text-[0.8125rem] text-neutral-500">Management: {dept.management_name}</span>
                      </span>
                    </span>
                    <AccountBadge dept={dept} />
                  </Link>
                </li>
              ))}
            </ul>
          )}
        </Card>

        <Card
          title="Recent activity"
          actions={
            <Link href="/admin/audit" className="inline-flex min-h-8 items-center text-sm font-medium text-brand-600 hover:text-brand-800">
              Full audit log
            </Link>
          }
        >
          {d.recent_activity.length === 0 ? (
            <p className="text-sm text-neutral-600">No activity recorded yet</p>
          ) : (
            <ol className="-my-2 divide-y divide-neutral-950/[0.06]">
              {d.recent_activity.slice(0, 6).map((entry) => (
                <li key={entry.id} className="flex items-baseline justify-between gap-4 py-3">
                  <span className="min-w-0">
                    <span className="block truncate text-sm font-medium text-neutral-950">{humanizeAction(entry.action)}</span>
                    <span className="block truncate text-[0.8125rem] text-neutral-500">
                      {entry.actor_username ?? (entry.actor_type === "SYSTEM" ? "System" : "—")}
                      {entry.department_code && <> · <span className="font-mono">{entry.department_code}</span></>}
                    </span>
                  </span>
                  <span className="shrink-0 text-[0.8125rem] tabular-nums text-neutral-500">{formatRelative(entry.occurred_at)}</span>
                </li>
              ))}
            </ol>
          )}
        </Card>
      </div>
    </>
  );
}
