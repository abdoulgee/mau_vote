"use client";

import { keepPreviousData, useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useState } from "react";

import { Avatar } from "@/components/elections";
import { Alert, Card, Input, Loading, PageHeader, Pagination } from "@/components/ui";
import { api, errorMessage, type CandidateSearchOut, type Page } from "@/lib/api";

const PAGE_SIZE = 25;

export default function AdminCandidatesPage() {
  const [q, setQ] = useState("");
  const [page, setPage] = useState(1);
  const candidates = useQuery({
    queryKey: ["admin", "candidates", { q, page }],
    queryFn: () => api<Page<CandidateSearchOut>>("/admin/candidates", { query: { q, page, page_size: PAGE_SIZE } }),
    placeholderData: keepPreviousData,
  });

  return (
    <>
      <PageHeader title="Candidates" description="Search candidates across all departments and years" />
      <Card>
        <Input
          className="mb-4 max-w-sm"
          type="search"
          placeholder="Name or matric number"
          aria-label="Search candidates"
          value={q}
          onChange={(e) => {
            setQ(e.target.value);
            setPage(1);
          }}
        />
        {candidates.isPending ? (
          <Loading />
        ) : candidates.isError ? (
          <Alert tone="error">{errorMessage(candidates.error)}</Alert>
        ) : candidates.data.items.length === 0 ? (
          <p className="py-6 text-sm text-neutral-600">No candidates found.</p>
        ) : (
          <>
            <ul className="divide-y divide-neutral-950/[0.06]">
              {candidates.data.items.map((c) => (
                <li key={c.id} className="flex items-center gap-3 py-3">
                  <Avatar name={c.full_name} photoUrl={c.photo_url} size={40} />
                  <div className="min-w-0 text-sm">
                    <p className="font-medium text-neutral-900">
                      {c.full_name}
                      {c.matric && <span className="font-normal text-neutral-600"> · {c.matric}</span>}
                    </p>
                    <p className="text-neutral-600">
                      {c.position_title} ·{" "}
                      <Link href={`/admin/elections/${c.election_id}`} className="text-brand-600 hover:text-brand-800">
                        {c.department_code} {c.election_title}
                      </Link>
                    </p>
                  </div>
                </li>
              ))}
            </ul>
            <Pagination page={page} pageSize={PAGE_SIZE} total={candidates.data.total} onPage={setPage} />
          </>
        )}
      </Card>
    </>
  );
}
