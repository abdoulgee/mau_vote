"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useParams } from "next/navigation";

import { VotingWindow } from "@/components/elections";
import { LifecycleActions } from "@/components/lifecycle-actions";
import { TurnoutCard } from "@/components/turnout-card";
import { Alert, Card, CopyField, Loading } from "@/components/ui";
import { api, type ElectionDetail, type ReadinessOut } from "@/lib/api";
import { useElection } from "@/lib/elections";
import { formatDateTime, MODE_LABELS } from "@/lib/format";

const STATUS_HELP: Record<string, string> = {
  DRAFT: "Set up the ballot and settings, then schedule the election.",
  SCHEDULED: "The ballot is locked. Voting opens automatically at the scheduled time.",
  OPEN: "Voting is in progress. Results stay hidden until voting closes.",
  CLOSED: "Voting has ended. Results are being counted.",
  RESULTS_PENDING: "Results are counted. Review and verify them, then publish.",
  RESULTS_VERIFIED: "Results are verified and ready to publish.",
  PUBLISHED: "Results are published. Archive the election when it no longer needs attention.",
  ARCHIVED: "This election is archived (read-only history).",
  CANCELLED: "This election was cancelled. Its record is kept for history.",
};

export default function ElectionOverviewPage() {
  const { id } = useParams<{ id: string }>();
  const election = useElection("elcom", id);
  if (!election.data) return <Loading />;
  const e = election.data;

  return (
    <div className="grid gap-6 xl:grid-cols-[2fr_1fr]">
      <div className="space-y-6">
        <Card title="Status" description={STATUS_HELP[e.status]}>
          <LifecycleActions election={e} area="elcom" />
          {(e.allowed_actions.includes("verify") || e.allowed_actions.includes("publish")) && (
            <Link
              href={`/elcom/elections/${e.id}/results`}
              className="inline-flex rounded-md bg-emerald-700 px-3.5 py-2 text-sm font-medium text-white hover:bg-emerald-800"
            >
              {e.allowed_actions.includes("verify") ? "Review & verify results" : "Publish results"}
            </Link>
          )}
          {e.status === "CANCELLED" && e.cancel_reason && (
            <p className="mt-3 text-sm text-slate-700">Reason: {e.cancel_reason}</p>
          )}
        </Card>
        {e.status === "DRAFT" && <Readiness election={e} />}
        {!["DRAFT", "SCHEDULED"].includes(e.status) && <TurnoutCard area="elcom" electionId={e.id} status={e.status} />}
        <Card title="Summary">
          <dl className="grid grid-cols-[10rem_1fr] gap-x-4 gap-y-3 text-sm">
            <dt className="text-slate-500">Voting mode</dt>
            <dd>{e.voting_mode ? MODE_LABELS[e.voting_mode] : "Not chosen"}</dd>
            <dt className="text-slate-500">Voting window</dt>
            <dd>
              <VotingWindow opensAt={e.opens_at} closesAt={e.closes_at} />
            </dd>
            <dt className="text-slate-500">Ballot</dt>
            <dd>
              {e.positions_count} positions, {e.candidates_count} candidates
            </dd>
            <dt className="text-slate-500">Matric codes</dt>
            <dd className="font-mono">{e.accepted_codes.join(", ")}</dd>
          </dl>
        </Card>
      </div>

      <div className="space-y-6">
        {e.status !== "DRAFT" && (
          <Card title="Public page" description="Share this link with students.">
            <CopyField
              value={`${typeof window === "undefined" ? "" : window.location.origin}${e.public_path}`}
              label="Public election link"
            />
          </Card>
        )}
        <Card title="Timeline">
          <ol className="space-y-2 text-sm">
            <TimelineItem label="Created" at={e.created_at} />
            <TimelineItem label="Scheduled" at={e.scheduled_at} />
            <TimelineItem label="Voting opened" at={e.opened_at} />
            <TimelineItem label="Voting closed" at={e.closed_at} note={e.close_reason} />
            <TimelineItem label="Cancelled" at={e.cancelled_at} />
          </ol>
        </Card>
      </div>
    </div>
  );
}

function TimelineItem({ label, at, note }: { label: string; at?: string | null; note?: string | null }) {
  if (!at) return null;
  return (
    <li>
      <span className="font-medium text-slate-900">{label}</span>{" "}
      <span className="text-slate-500">{formatDateTime(at)}</span>
      {note && <p className="text-slate-600">“{note}”</p>}
    </li>
  );
}

function Readiness({ election }: { election: ElectionDetail }) {
  const readiness = useQuery({
    queryKey: ["elcom", "readiness", election.id, election.version],
    queryFn: () => api<ReadinessOut>(`/elcom/elections/${election.id}/readiness`),
  });
  if (!readiness.data) return null;
  const fixLink: Record<string, string> = {
    positions: "ballot",
    candidates: "ballot",
    seats: "ballot",
  };

  return (
    <Card
      title="Ready to schedule?"
      description={readiness.data.ready ? "Everything is in place." : "Complete these items first."}
    >
      {readiness.data.ready && <Alert tone="success">You can schedule this election.</Alert>}
      <ul className="space-y-2 text-sm">
        {readiness.data.checks.map((check) => (
          <li key={check.code} className="flex items-start gap-2">
            <span aria-hidden className={check.ok ? "text-emerald-600" : "text-red-600"}>
              {check.ok ? "✓" : "✗"}
            </span>
            <span className={check.ok ? "text-slate-500" : "text-slate-900"}>
              {check.message}{" "}
              {!check.ok && (
                <Link
                  href={`/elcom/elections/${election.id}/${fixLink[check.code] ?? "settings"}`}
                  className="font-medium text-emerald-700 hover:underline"
                >
                  Fix
                </Link>
              )}
            </span>
          </li>
        ))}
      </ul>
    </Card>
  );
}
