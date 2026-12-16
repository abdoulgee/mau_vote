"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useState } from "react";

import { AccountBadge } from "@/components/account-badge";
import { AuditTable } from "@/components/audit-table";
import { ConfirmDialog } from "@/components/confirm-dialog";
import { StatusBadge } from "@/components/elections";
import { HistoryList } from "@/components/history-list";
import { Alert, Button, Card, CopyField, Loading, PageHeader } from "@/components/ui";
import {
  api,
  errorMessage,
  type AuditLogOut,
  type DepartmentOut,
  type ElectionSummary,
  type HistoryItem,
  type Page,
  type SetupLinkOut,
} from "@/lib/api";
import { formatDateTime, formatRelative } from "@/lib/format";

import { EditDepartment } from "./edit-department";

type Action = "reset" | "disable" | "enable" | "revoke" | "deactivate" | "activate";

const ACTIONS: Record<
  Action,
  { path: string; title: string; confirm: string; tone: "primary" | "danger"; body: (d: DepartmentOut) => string }
> = {
  reset: {
    path: "account/reset-password",
    title: "Issue a password reset link?",
    confirm: "Issue reset link",
    tone: "danger",
    body: (d) =>
      `The current ${d.management_name} password stops working immediately and every signed-in device is signed out. The account stays locked until someone uses the new one-time link.`,
  },
  disable: {
    path: "account/disable",
    title: "Disable this account?",
    confirm: "Disable account",
    tone: "danger",
    body: (d) => `${d.management_name} will be signed out everywhere and cannot sign in until you enable the account again.`,
  },
  enable: {
    path: "account/enable",
    title: "Enable this account?",
    confirm: "Enable account",
    tone: "primary",
    body: () => "The account will be able to sign in again with its existing password.",
  },
  revoke: {
    path: "account/revoke-sessions",
    title: "Sign out all devices?",
    confirm: "Sign out everywhere",
    tone: "danger",
    body: () => "Everyone using this account is signed out. The password does not change.",
  },
  deactivate: {
    path: "deactivate",
    title: "Deactivate this department?",
    confirm: "Deactivate department",
    tone: "danger",
    body: (d) =>
      `${d.management_name} is signed out and cannot sign in while the department is inactive. Its records are kept and it can be reactivated.`,
  },
  activate: {
    path: "activate",
    title: "Reactivate this department?",
    confirm: "Reactivate",
    tone: "primary",
    body: (d) => `${d.management_name} will be able to sign in again.`,
  },
};

export default function DepartmentDetailPage() {
  const { id } = useParams<{ id: string }>();
  const queryClient = useQueryClient();
  const [pending, setPending] = useState<Action | null>(null);
  const [resetLink, setResetLink] = useState<SetupLinkOut | null>(null);

  const department = useQuery({
    queryKey: ["admin", "department", id],
    queryFn: () => api<DepartmentOut>(`/admin/departments/${id}`),
  });
  const activity = useQuery({
    queryKey: ["admin", "audit", { department_id: id }],
    queryFn: () => api<Page<AuditLogOut>>("/admin/audit-logs", { query: { department_id: id, page_size: 15 } }),
  });

  const elections = useQuery({
    queryKey: ["admin", "elections", { departmentId: id }],
    queryFn: () => api<Page<ElectionSummary>>("/admin/elections", { query: { department_id: id, page_size: 100 } }),
  });

  const history = useQuery({
    queryKey: ["admin", "department-history", id],
    queryFn: () => api<HistoryItem[]>(`/admin/departments/${id}/history`),
  });

  const act = useMutation({
    mutationFn: (action: Action) => api<unknown>(`/admin/departments/${id}/${ACTIONS[action].path}`, { method: "POST" }),
    onSuccess: (result, action) => {
      if (action === "reset") setResetLink(result as SetupLinkOut);
      setPending(null);
      queryClient.invalidateQueries({ queryKey: ["admin"] });
    },
  });

  if (department.isPending) return <Loading />;
  if (department.isError) return <Alert tone="error">{errorMessage(department.error)}</Alert>;
  const d = department.data;
  const account = d.account;

  return (
    <>
      <PageHeader
        back={{ href: "/admin/departments", label: "All departments" }}
        meta={
          <span className="font-mono">
            {d.code}
            {d.extra_codes.length > 0 && <span className="font-sans"> · also accepts </span>}
            {d.extra_codes.join(", ")}
          </span>
        }
        title={d.name}
        description={`Management (ELCOM): ${d.management_name}`}
        actions={<div><AccountBadge dept={d} /></div>}
      />

      {resetLink && (
        <Card className="mb-6" title="New one-time link">
          <div className="space-y-3">
            <Alert tone="warning" title="Copy this link now. It will not be shown again">
              Hand it privately to {d.management_name}. It expires {formatDateTime(resetLink.expires_at)}.
            </Alert>
            <CopyField value={resetLink.link} label="Password link" />
            <Button variant="secondary" onClick={() => setResetLink(null)}>
              Done
            </Button>
          </div>
        </Card>
      )}

      <div className="grid gap-6 xl:grid-cols-2">
        <EditDepartment department={d} />

        <div className="space-y-6">
          <Card title="Management account" description="The department's single ELCOM login.">
            {account ? (
              <div className="space-y-4">
                <dl className="grid grid-cols-2 gap-x-4 gap-y-3 text-sm">
                  <dt className="text-neutral-600">Username</dt>
                  <dd className="font-mono text-neutral-900">{account.username}</dd>
                  <dt className="text-neutral-600">Password</dt>
                  <dd className="text-neutral-900">{account.has_password ? "Set" : "Not set (awaiting setup link)"}</dd>
                  <dt className="text-neutral-600">Status</dt>
                  <dd className="text-neutral-900">
                    {account.is_active ? "Enabled" : "Disabled"}
                    {account.is_locked && " · temporarily locked"}
                  </dd>
                  <dt className="text-neutral-600">Last sign-in</dt>
                  <dd className="text-neutral-900">{formatRelative(account.last_login_at)}</dd>
                  <dt className="text-neutral-600">Signed-in devices</dt>
                  <dd className="text-neutral-900">{account.active_sessions}</dd>
                </dl>
                <div className="flex flex-wrap gap-2">
                  <Button variant="secondary" onClick={() => setPending("reset")}>
                    {account.has_password ? "Reset password" : "New setup link"}
                  </Button>
                  {account.active_sessions > 0 && (
                    <Button variant="secondary" onClick={() => setPending("revoke")}>
                      Sign out all devices
                    </Button>
                  )}
                  {account.is_active ? (
                    <Button variant="danger" onClick={() => setPending("disable")}>
                      Disable account
                    </Button>
                  ) : (
                    <Button onClick={() => setPending("enable")}>Enable account</Button>
                  )}
                </div>
              </div>
            ) : (
              <Alert tone="error">This department has no management account.</Alert>
            )}
          </Card>

          <Card title="Department status">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <p className="text-sm text-neutral-600">
                {d.is_active
                  ? "Active. Its management account can sign in."
                  : "Inactive. Its management account cannot sign in."}
              </p>
              {d.is_active ? (
                <Button variant="danger" onClick={() => setPending("deactivate")}>
                  Deactivate
                </Button>
              ) : (
                <Button onClick={() => setPending("activate")}>Reactivate</Button>
              )}
            </div>
          </Card>
        </div>
      </div>

      <Card className="mt-6" title="Elections">
        {elections.data && elections.data.items.length > 0 ? (
          <ul className="divide-y divide-neutral-950/[0.06]">
            {elections.data.items.map((e) => (
              <li key={e.id} className="flex flex-wrap items-center justify-between gap-3 py-2.5">
                <Link href={`/admin/elections/${e.id}`} className="font-medium text-neutral-950 hover:text-brand-700">
                  {e.title} <span className="font-normal text-neutral-600">({e.year})</span>
                </Link>
                <StatusBadge status={e.status} />
              </li>
            ))}
          </ul>
        ) : (
          <p className="text-sm text-neutral-600">No elections yet.</p>
        )}
      </Card>

      <Card className="mt-6" title="Results history" description="Counted elections and who was elected, including results not yet published.">
        {history.isPending ? (
          <Loading />
        ) : history.isError ? (
          <Alert tone="error">{errorMessage(history.error)}</Alert>
        ) : (
          <HistoryList items={history.data} hrefFor={(item) => `/admin/elections/${item.election_id}/results`} />
        )}
      </Card>

      <Card className="mt-6" title="Recent activity">
        {activity.isPending ? (
          <Loading />
        ) : activity.isError ? (
          <Alert tone="error">{errorMessage(activity.error)}</Alert>
        ) : (
          <AuditTable entries={activity.data.items} showIp />
        )}
      </Card>

      {pending && (
        <ConfirmDialog
          open
          title={ACTIONS[pending].title}
          confirmLabel={ACTIONS[pending].confirm}
          tone={ACTIONS[pending].tone}
          loading={act.isPending}
          error={act.isError ? errorMessage(act.error) : null}
          onConfirm={() => act.mutate(pending)}
          onClose={() => {
            setPending(null);
            act.reset();
          }}
        >
          <p>{ACTIONS[pending].body(d)}</p>
        </ConfirmDialog>
      )}
    </>
  );
}
