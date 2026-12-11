"use client";

import { keepPreviousData, useMutation, useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { AuditTable } from "@/components/audit-table";
import { Alert, Button, Card, Input, Loading, PageHeader, Pagination } from "@/components/ui";
import {
  api,
  errorMessage,
  type AuditLogOut,
  type ChainVerificationOut,
  type DepartmentOut,
  type Page,
} from "@/lib/api";

const PAGE_SIZE = 50;

export default function AuditPage() {
  const [action, setAction] = useState("");
  const [departmentId, setDepartmentId] = useState("");
  const [page, setPage] = useState(1);

  const departments = useQuery({
    queryKey: ["admin", "departments", { all: true }],
    queryFn: () => api<Page<DepartmentOut>>("/admin/departments", { query: { page_size: 100 } }),
  });
  const logs = useQuery({
    queryKey: ["admin", "audit", { action, departmentId, page }],
    queryFn: () =>
      api<Page<AuditLogOut>>("/admin/audit-logs", {
        query: { action, department_id: departmentId, page, page_size: PAGE_SIZE },
      }),
    placeholderData: keepPreviousData,
  });
  const verify = useMutation({
    mutationFn: () => api<ChainVerificationOut>("/admin/audit-logs/verify"),
  });

  return (
    <>
      <PageHeader
        title="Audit log"
        description="Every administrative action, in an append-only, hash-chained log. Ballot choices are never recorded here."
        actions={
          <Button variant="secondary" onClick={() => verify.mutate()} loading={verify.isPending}>
            Verify integrity
          </Button>
        }
      />

      {verify.isSuccess &&
        (verify.data.ok ? (
          <div className="mb-4">
            <Alert tone="success" title="Audit log intact">
              All {verify.data.checked} entries verified against the hash chain.
              {verify.data.latest_hash && (
                <span className="mt-2 block">
                  Record this somewhere off the server (print it, or email it to the department heads). If the newest entries were ever
                  deleted, the log would no longer reach this point:
                  <span className="mt-1 block font-mono text-xs break-all">
                    #{verify.data.latest_id} {verify.data.latest_hash}
                  </span>
                </span>
              )}
            </Alert>
          </div>
        ) : (
          <div className="mb-4">
            <Alert tone="error" title="Audit log has been tampered with">
              The hash chain breaks at entry #{verify.data.first_broken_id}. Preserve the server and backups and
              investigate before making further changes.
            </Alert>
          </div>
        ))}
      {verify.isError && (
        <div className="mb-4">
          <Alert tone="error">{errorMessage(verify.error)}</Alert>
        </div>
      )}

      <Card>
        <div className="mb-4 flex flex-wrap gap-3">
          <Input
            className="max-w-xs"
            placeholder="Action starts with… e.g. department."
            aria-label="Filter by action"
            value={action}
            onChange={(e) => {
              setAction(e.target.value);
              setPage(1);
            }}
          />
          <select
            aria-label="Filter by department"
            className="rounded-[10px] bg-surface px-3 py-2 text-sm shadow-[inset_0_0_0_1px_color-mix(in_srgb,var(--color-neutral-950)_14%,transparent)]"
            value={departmentId}
            onChange={(e) => {
              setDepartmentId(e.target.value);
              setPage(1);
            }}
          >
            <option value="">All departments</option>
            {departments.data?.items.map((d) => (
              <option key={d.id} value={d.id}>
                {d.code} — {d.name}
              </option>
            ))}
          </select>
        </div>

        {logs.isPending ? (
          <Loading />
        ) : logs.isError ? (
          <Alert tone="error">{errorMessage(logs.error)}</Alert>
        ) : (
          <>
            <AuditTable entries={logs.data.items} showDepartment showIp />
            <Pagination page={page} pageSize={PAGE_SIZE} total={logs.data.total} onPage={setPage} />
          </>
        )}
      </Card>
    </>
  );
}
