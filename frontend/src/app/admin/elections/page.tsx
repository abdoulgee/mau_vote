"use client";

import { keepPreviousData, useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useState } from "react";

import { StatusBadge, VotingWindow } from "@/components/elections";
import { Alert, Card, Input, Loading, PageHeader, Pagination, Select } from "@/components/ui";
import { api, errorMessage, type DepartmentOut, type ElectionSummary, type Page } from "@/lib/api";
import { STATUS_LABELS } from "@/lib/format";

const PAGE_SIZE = 25;

export default function AdminElectionsPage() {
  const [q, setQ] = useState("");
  const [departmentId, setDepartmentId] = useState("");
  const [status, setStatus] = useState("");
  const [page, setPage] = useState(1);

  const departments = useQuery({
    queryKey: ["admin", "departments", { all: true }],
    queryFn: () => api<Page<DepartmentOut>>("/admin/departments", { query: { page_size: 100 } }),
  });
  const elections = useQuery({
    queryKey: ["admin", "elections", { q, departmentId, status, page }],
    queryFn: () =>
      api<Page<ElectionSummary>>("/admin/elections", {
        query: { q, department_id: departmentId, status, page, page_size: PAGE_SIZE },
      }),
    placeholderData: keepPreviousData,
  });

  const reset = () => setPage(1);

  return (
    <>
      <PageHeader title="Elections" description="Every department's elections. Election content is managed by each ELCOM." />
      <Card>
        <div className="mb-4 flex flex-wrap gap-3">
          <Input
            className="max-w-xs"
            type="search"
            placeholder="Search titles"
            aria-label="Search elections"
            value={q}
            onChange={(e) => {
              setQ(e.target.value);
              reset();
            }}
          />
          <Select
            aria-label="Filter by department"
            value={departmentId}
            onChange={(e) => {
              setDepartmentId(e.target.value);
              reset();
            }}
          >
            <option value="">All departments</option>
            {departments.data?.items.map((d) => (
              <option key={d.id} value={d.id}>
                {d.code} — {d.name}
              </option>
            ))}
          </Select>
          <Select
            aria-label="Filter by status"
            value={status}
            onChange={(e) => {
              setStatus(e.target.value);
              reset();
            }}
          >
            <option value="">Any status</option>
            {Object.entries(STATUS_LABELS).map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </Select>
        </div>
        {elections.isPending ? (
          <Loading />
        ) : elections.isError ? (
          <Alert tone="error">{errorMessage(elections.error)}</Alert>
        ) : elections.data.items.length === 0 ? (
          <p className="py-6 text-sm text-neutral-600">No elections match.</p>
        ) : (
          <>
            <div className="-mx-4 overflow-x-auto sm:-mx-5">
              <table className="stack-table min-w-full text-left text-sm">
                <thead className="border-b border-neutral-950/[0.07] bg-neutral-50 text-[0.8125rem] text-neutral-600">
                  <tr>
                    <th className="px-5 py-2 font-medium">Dept.</th>
                    <th className="px-5 py-2 font-medium">Election</th>
                    <th className="px-5 py-2 font-medium">Status</th>
                    <th className="px-5 py-2 font-medium">Voting</th>
                    <th className="px-5 py-2 font-medium">Ballot</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-neutral-950/[0.06]">
                  {elections.data.items.map((e) => (
                    <tr key={e.id} className="hover:bg-neutral-50">
                      <td data-label="Department" className="px-5 py-3 font-semibold">{e.department_code}</td>
                      <td data-primary className="px-5 py-3">
                        <Link href={`/admin/elections/${e.id}`} className="font-medium text-neutral-950 hover:text-brand-700">
                          {e.title}
                        </Link>
                        <span className="block text-xs text-neutral-600">{e.year}</span>
                      </td>
                      <td data-label="Status" className="px-5 py-3">
                        <StatusBadge status={e.status} />
                      </td>
                      <td data-label="Voting" className="px-5 py-3 text-neutral-600">
                        <VotingWindow opensAt={e.opens_at} closesAt={e.closes_at} />
                      </td>
                      <td data-label="Ballot" className="px-5 py-3 text-neutral-600">
                        {e.positions_count} positions · {e.candidates_count} candidates
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <Pagination page={page} pageSize={PAGE_SIZE} total={elections.data.total} onPage={setPage} />
          </>
        )}
      </Card>
    </>
  );
}
