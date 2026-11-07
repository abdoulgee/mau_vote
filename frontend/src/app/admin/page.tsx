"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";

import { AuditTable } from "@/components/audit-table";
import { AccountBadge } from "@/components/account-badge";
import { StatusBadge, VotingWindow } from "@/components/elections";
import { Icon } from "@/components/icons";
import { Alert, Card, Greeting, Loading, QuickAction, Stat, SummaryCard } from "@/components/ui";
import { api, errorMessage, type AdminDashboardOut, type DepartmentOut, type Page } from "@/lib/api";
import { useMe } from "@/lib/auth";
import { DashboardSkeleton } from "@/components/skeletons";

export default function AdminDashboardPage() {
  const me = useMe();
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

  return (
    <>
      <Greeting
        name={me.data?.username ?? "Administrator"}
        subtitle="System Administration"
        badge={
          <span aria-hidden className="grid size-14 place-items-center rounded-2xl bg-brand-50 text-brand-500">
            <Icon name="user" className="size-7" />
          </span>
        }
      />

      <SummaryCard
        title={`${d.elections_in_progress.length} ${d.elections_in_progress.length === 1 ? "election" : "elections"} in progress`}
        subtitle={`${d.elections_total} in total · scheduled, open or awaiting results`}
        href="/admin/elections"
        linkLabel="All elections"
      >
        {d.elections_in_progress.length > 0 && (
          <ul className="space-y-2">
            {d.elections_in_progress.map((e) => (
              <li key={e.id}>
                <Link
                  href={`/admin/elections/${e.id}`}
                  className="flex flex-wrap items-center justify-between gap-2 rounded-2xl bg-white/[0.06] px-3.5 py-3 hover:bg-white/10"
                >
                  <span className="min-w-0">
                    <span className="font-semibold">{e.department_code}</span> <span className="text-neutral-300">— {e.title}</span>
                    <span className="block text-xs text-neutral-400">
                      <VotingWindow opensAt={e.opens_at} closesAt={e.closes_at} />
                    </span>
                  </span>
                  <StatusBadge status={e.status} />
                </Link>
              </li>
            ))}
          </ul>
        )}
      </SummaryCard>

      <nav aria-label="Quick actions" className="mt-4 grid grid-cols-4 gap-2 sm:gap-3">
        <QuickAction href="/admin/departments" icon="building" label="Departments" />
        <QuickAction href="/admin/elections" icon="ballot" label="Elections" />
        <QuickAction href="/admin/reports" icon="chart" label="Reports" />
        <QuickAction href="/admin/audit" icon="list" label="Audit" />
      </nav>

      <div className="mt-6 grid grid-cols-2 gap-3 sm:gap-4 lg:grid-cols-4">
        <Stat label="Departments" value={d.departments_total} hint={`${d.departments_active} active`} />
        <Stat label="Awaiting password setup" value={d.accounts_pending_setup} />
        <Stat label="Disabled accounts" value={d.accounts_disabled} />
        <Stat label="Locked accounts" value={d.accounts_locked} hint="Unlock automatically" />
      </div>

      <div className="mt-6 grid gap-6 xl:grid-cols-2">
        <Card
          title="Departments"
          actions={
            <Link href="/admin/departments" className="text-sm font-medium text-brand-700 hover:underline">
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
              <Link href="/admin/departments" className="font-medium text-brand-700 hover:underline">
                Create the first one
              </Link>
              .
            </p>
          ) : (
            <ul className="divide-y divide-neutral-100">
              {departments.data.items.map((dept) => (
                <li key={dept.id} className="flex items-center justify-between gap-3 py-2.5">
                  <Link href={`/admin/departments/${dept.id}`} className="min-w-0 hover:underline">
                    <span className="font-semibold text-neutral-900">{dept.code}</span>{" "}
                    <span className="text-neutral-600">— {dept.name}</span>
                    <span className="block text-xs text-neutral-600">Management: {dept.management_name}</span>
                  </Link>
                  <AccountBadge dept={dept} />
                </li>
              ))}
            </ul>
          )}
        </Card>

        <Card
          title="Recent activity"
          actions={
            <Link href="/admin/audit" className="text-sm font-medium text-brand-700 hover:underline">
              Full audit log
            </Link>
          }
        >
          <AuditTable entries={d.recent_activity.slice(0, 5)} showDepartment />
        </Card>
      </div>
    </>
  );
}
