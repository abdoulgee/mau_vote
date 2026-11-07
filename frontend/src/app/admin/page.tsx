"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";

import { AuditTable } from "@/components/audit-table";
import { AccountBadge } from "@/components/account-badge";
import { StatusBadge, VotingWindow } from "@/components/elections";
import { Alert, Card, Loading, PageHeader, Stat } from "@/components/ui";
import { api, errorMessage, type AdminDashboardOut, type DepartmentOut, type Page } from "@/lib/api";

export default function AdminDashboardPage() {
  const dashboard = useQuery({
    queryKey: ["admin", "dashboard"],
    queryFn: () => api<AdminDashboardOut>("/admin/dashboard"),
  });
  const departments = useQuery({
    queryKey: ["admin", "departments", { page: 1, q: "" }],
    queryFn: () => api<Page<DepartmentOut>>("/admin/departments", { query: { page_size: 100 } }),
  });

  if (dashboard.isPending) return <Loading />;
  if (dashboard.isError) return <Alert tone="error">{errorMessage(dashboard.error)}</Alert>;
  const d = dashboard.data;

  return (
    <>
      <PageHeader title="Dashboard" description="Departments and account health across the university." />

      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        <Stat label="Departments" value={d.departments_total} hint={`${d.departments_active} active`} />
        <Stat label="Awaiting password setup" value={d.accounts_pending_setup} />
        <Stat label="Disabled accounts" value={d.accounts_disabled} />
        <Stat label="Locked accounts" value={d.accounts_locked} hint="Unlock automatically" />
      </div>

      <Card
        className="mt-6"
        title="Elections in progress"
        description={`${d.elections_total} elections in total`}
        actions={
          <Link href="/admin/elections" className="text-sm font-medium text-brand-700 hover:underline">
            All elections
          </Link>
        }
      >
        {d.elections_in_progress.length === 0 ? (
          <p className="text-sm text-neutral-600">No election is scheduled, open or awaiting results.</p>
        ) : (
          <ul className="divide-y divide-neutral-100">
            {d.elections_in_progress.map((e) => (
              <li key={e.id} className="flex flex-wrap items-center justify-between gap-3 py-2.5">
                <Link href={`/admin/elections/${e.id}`} className="min-w-0 hover:underline">
                  <span className="font-semibold text-neutral-900">{e.department_code}</span>{" "}
                  <span className="text-neutral-700">— {e.title}</span>
                  <span className="block text-xs text-neutral-600">
                    <VotingWindow opensAt={e.opens_at} closesAt={e.closes_at} />
                  </span>
                </Link>
                <StatusBadge status={e.status} />
              </li>
            ))}
          </ul>
        )}
      </Card>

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
          <AuditTable entries={d.recent_activity} showDepartment />
        </Card>
      </div>
    </>
  );
}
