"use client";

import { keepPreviousData, useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useState } from "react";

import { AccountBadge } from "@/components/account-badge";
import { Alert, Button, Card, EmptyState, Input, Loading, PageHeader, Pagination } from "@/components/ui";
import { api, errorMessage, type DepartmentOut, type Page } from "@/lib/api";
import { formatRelative } from "@/lib/format";

import { CreateDepartment } from "./create-department";

const PAGE_SIZE = 25;

export default function DepartmentsPage() {
  const [q, setQ] = useState("");
  const [page, setPage] = useState(1);
  const [creating, setCreating] = useState(false);

  const departments = useQuery({
    queryKey: ["admin", "departments", { q, page }],
    queryFn: () =>
      api<Page<DepartmentOut>>("/admin/departments", { query: { q, page, page_size: PAGE_SIZE } }),
    placeholderData: keepPreviousData,
  });

  return (
    <>
      <PageHeader
        title="Departments"
        description="Each department is run by its management body, which acts as its ELCOM"
        actions={!creating && <Button onClick={() => setCreating(true)}>New department</Button>}
      />

      {creating && <CreateDepartment onClose={() => setCreating(false)} />}

      <Card>
        <div className="mb-4 max-w-sm">
          <Input
            type="search"
            placeholder="Search by name, code or management"
            aria-label="Search departments"
            value={q}
            onChange={(e) => {
              setQ(e.target.value);
              setPage(1);
            }}
          />
        </div>
        {departments.isPending ? (
          <Loading />
        ) : departments.isError ? (
          <Alert tone="error">{errorMessage(departments.error)}</Alert>
        ) : departments.data.items.length === 0 ? (
          <EmptyState title={q ? "No departments match" : "No departments yet"} text={q ? "Try another name or code." : "Create the first department with the button above."} />
        ) : (
          <>
            <div className="-mx-4 overflow-x-auto sm:-mx-5">
              <table className="stack-table min-w-full text-left text-sm">
                <thead className="border-b border-neutral-950/[0.07] bg-neutral-50 text-[0.8125rem] text-neutral-600">
                  <tr>
                    <th className="px-5 py-2 font-medium">Code</th>
                    <th className="px-5 py-2 font-medium">Department</th>
                    <th className="px-5 py-2 font-medium">Management (ELCOM)</th>
                    <th className="px-5 py-2 font-medium">Account</th>
                    <th className="px-5 py-2 font-medium">Last sign-in</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-neutral-950/[0.06]">
                  {departments.data.items.map((dept) => (
                    <tr key={dept.id} className="hover:bg-neutral-50">
                      <td data-primary className="px-5 py-3 font-semibold">
                        <Link href={`/admin/departments/${dept.id}`} className="text-neutral-950 hover:text-brand-700">
                          {dept.code}
                        </Link>
                      </td>
                      <td data-label="Department" className="px-5 py-3 text-neutral-800">{dept.name}</td>
                      <td data-label="ELCOM" className="px-5 py-3 text-neutral-700">
                        {dept.management_name}
                        {dept.account && (
                          <span className="block text-xs text-neutral-600">login: {dept.account.username}</span>
                        )}
                      </td>
                      <td data-label="Account" className="px-5 py-3">
                        <AccountBadge dept={dept} />
                      </td>
                      <td data-label="Last sign-in" className="px-5 py-3 text-neutral-600">{formatRelative(dept.account?.last_login_at)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <Pagination page={page} pageSize={PAGE_SIZE} total={departments.data.total} onPage={setPage} />
          </>
        )}
      </Card>
    </>
  );
}
