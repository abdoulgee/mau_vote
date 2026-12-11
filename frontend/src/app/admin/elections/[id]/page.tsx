"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useParams } from "next/navigation";

import { AuditTable } from "@/components/audit-table";
import { BallotView, StatusBadge, VotingWindow } from "@/components/elections";
import { LifecycleActions } from "@/components/lifecycle-actions";
import { TurnoutCard } from "@/components/turnout-card";
import { Alert, Card, Loading, PageHeader } from "@/components/ui";
import { api, errorMessage, type AuditLogOut, type Page, type RegistrySummary } from "@/lib/api";
import { useElection } from "@/lib/elections";
import { formatDateTime, MODE_LABELS } from "@/lib/format";

export default function AdminElectionPage() {
  const { id } = useParams<{ id: string }>();
  const election = useElection("admin", id);
  const activity = useQuery({
    queryKey: ["admin", "audit", { election: id }],
    queryFn: () => api<Page<AuditLogOut>>("/admin/audit-logs", { query: { election_id: id, page_size: 50 } }),
    select: (page) => page.items,
  });

  const registry = useQuery({
    queryKey: ["admin", "voters-summary", id],
    queryFn: () => api<RegistrySummary>(`/admin/elections/${id}/voters/summary`),
  });

  if (election.isPending) return <Loading />;
  if (election.isError) return <Alert tone="error">{errorMessage(election.error)}</Alert>;
  const e = election.data;

  return (
    <>
      <PageHeader
        back={{ href: "/admin/elections", label: "All elections" }}
        title={e.title}
        meta={<><span className="font-mono">{e.department_code}</span> · {e.department_name} · managed by {e.management_name}</>}
        actions={<div><StatusBadge status={e.status} /></div>}
      />

      <div className="grid gap-6 xl:grid-cols-[2fr_1fr]">
        <div className="space-y-6">
        {!["DRAFT", "SCHEDULED"].includes(e.status) && <TurnoutCard area="admin" electionId={e.id} status={e.status} />}
        <section>
          <h2 className="font-display text-base font-semibold text-neutral-950">Ballot</h2>
          <p className="mt-0.5 mb-4 text-sm text-neutral-600">Read-only. Only the department&apos;s ELCOM can change it.</p>
          <BallotView positions={e.positions} showMatric />
        </section>
        </div>
        <div className="space-y-6">
          <Card title="Details">
            <dl className="grid grid-cols-[8rem_1fr] gap-x-3 gap-y-2 text-sm">
              <dt className="text-neutral-600">Mode</dt>
              <dd>{e.voting_mode ? MODE_LABELS[e.voting_mode] : "Not chosen"}</dd>
              <dt className="text-neutral-600">Window</dt>
              <dd>
                <VotingWindow opensAt={e.opens_at} closesAt={e.closes_at} />
              </dd>
              <dt className="text-neutral-600">Codes</dt>
              <dd className="font-mono">{e.accepted_codes.join(", ")}</dd>
              <dt className="text-neutral-600">Created</dt>
              <dd>{formatDateTime(e.created_at)}</dd>
              {e.cancel_reason && (
                <>
                  <dt className="text-neutral-600">Cancelled</dt>
                  <dd>{e.cancel_reason}</dd>
                </>
              )}
            </dl>
          </Card>
          {["RESULTS_PENDING", "RESULTS_VERIFIED", "PUBLISHED", "ARCHIVED", "CLOSED"].includes(e.status) && (
            <Card
              title="Results"
              actions={
                <Link href={`/admin/elections/${e.id}/results`} className="inline-flex min-h-8 items-center text-sm font-medium text-brand-600 hover:text-brand-800">
                  View results
                </Link>
              }
            />
          )}
          <Card
            title="Voter registry"
            actions={
              <Link href={`/admin/elections/${e.id}/voters`} className="inline-flex min-h-8 items-center text-sm font-medium text-brand-600 hover:text-brand-800">
                Open registry
              </Link>
            }
          >
            {registry.data ? (
              <dl className="grid grid-cols-3 gap-3 text-sm">
                {[
                  ["Registered", registry.data.total],
                  ["Eligible", registry.data.eligible],
                  ["Pending", registry.data.pending],
                  ["Rejected", registry.data.rejected],
                  ["Voted", registry.data.voted],
                  ["Disputed", registry.data.disputed],
                ].map(([label, value]) => (
                  <div key={label}>
                    <dt className="text-xs text-neutral-600">{label}</dt>
                    <dd className="text-xl font-medium tabular-nums">{value}</dd>
                  </div>
                ))}
              </dl>
            ) : (
              <Loading />
            )}
          </Card>
          {e.allowed_actions.length > 0 && (
            <Card
              title="Emergency actions"
              description="Cancel only when an election cannot continue fairly. The reason is recorded in the audit log."
            >
              <LifecycleActions election={e} area="admin" />
            </Card>
          )}
        </div>
      </div>

      <Card className="mt-6" title="Election activity">
        {activity.data ? <AuditTable entries={activity.data} showIp /> : <Loading />}
      </Card>
    </>
  );
}
