"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useParams } from "next/navigation";

import { VotingWindow } from "@/components/elections";
import { LifecycleActions } from "@/components/lifecycle-actions";
import { TurnoutCard } from "@/components/turnout-card";
import { Card, CopyField, Loading, buttonClass } from "@/components/ui";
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
        {e.status === "DRAFT" && <Readiness election={e} />}
        <Card title="Status" description={STATUS_HELP[e.status]}>
          <LifecycleActions election={e} area="elcom" />
          {(e.allowed_actions.includes("verify") || e.allowed_actions.includes("publish")) && (
            <Link
              href={`/elcom/elections/${e.id}/results`}
              className={buttonClass()}
            >
              {e.allowed_actions.includes("verify") ? "Review & verify results" : "Publish results"}
            </Link>
          )}
          {e.status === "CANCELLED" && e.cancel_reason && (
            <p className="mt-3 text-sm text-neutral-700">Reason: {e.cancel_reason}</p>
          )}
        </Card>
        {!["DRAFT", "SCHEDULED"].includes(e.status) && <TurnoutCard area="elcom" electionId={e.id} status={e.status} />}
        <Card title="Summary">
          <dl className="grid grid-cols-[10rem_1fr] gap-x-4 gap-y-3 text-sm">
            <dt className="text-neutral-600">Voting mode</dt>
            <dd>{e.voting_mode ? MODE_LABELS[e.voting_mode] : "Not chosen"}</dd>
            <dt className="text-neutral-600">Voting window</dt>
            <dd>
              <VotingWindow opensAt={e.opens_at} closesAt={e.closes_at} />
            </dd>
            <dt className="text-neutral-600">Ballot</dt>
            <dd>
              {e.positions_count} positions, {e.candidates_count} candidates
            </dd>
            <dt className="text-neutral-600">Matric codes</dt>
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
      <span className="font-medium text-neutral-900">{label}</span>{" "}
      <span className="text-neutral-600">{formatDateTime(at)}</span>
      {note && <p className="text-neutral-600">“{note}”</p>}
    </li>
  );
}

// Readiness checks, grouped into the steps an ELCOM follows to set up an election.
const STEPS = [
  { title: "Ballot", text: "Positions and their candidates.", tab: "ballot", codes: ["positions", "candidates", "seats"] },
  {
    title: "Voting rules",
    text: "Voting mode, opening and closing times, matric format.",
    tab: "settings",
    codes: ["voting_mode", "open_mode_ack", "schedule_set", "opens_in_future", "window_length", "matric_pattern"],
  },
  { title: "Registration", text: "The form students fill in, and when it is open.", tab: "voter-form", codes: ["registration_window"] },
] as const;

function Readiness({ election }: { election: ElectionDetail }) {
  const readiness = useQuery({
    queryKey: ["elcom", "readiness", election.id, election.version],
    queryFn: () => api<ReadinessOut>(`/elcom/elections/${election.id}/readiness`),
  });
  if (!readiness.data) return null;
  const checks = readiness.data.checks;
  const steps = STEPS.filter((step) => step.tab !== "voter-form" || election.voting_mode !== "OPEN").map((step) => {
    const failing = checks.filter((c) => (step.codes as readonly string[]).includes(c.code) && !c.ok);
    // Registration only means something once Registry mode is chosen.
    const waiting = step.tab === "voter-form" && election.voting_mode !== "REGISTRY";
    return {
      ...step,
      done: failing.length === 0 && !waiting,
      problem: waiting ? "Choose Registry mode in Voting rules first." : failing[0]?.message,
    };
  });
  const current = steps.findIndex((step) => !step.done);

  return (
    <Card title="Set up your election" description="Finish each step, then schedule. Students see nothing until you schedule.">
      <ol className="space-y-3">
        {steps.map((step, i) => (
          <li key={step.title} className={`flex gap-3 rounded-2xl p-3 ${i === current ? "bg-brand-50 ring-1 ring-brand-100" : ""}`}>
            <StepDot state={step.done ? "done" : i === current ? "current" : "todo"} n={i + 1} />
            <div className="min-w-0 flex-1">
              <p className="font-semibold text-neutral-950">{step.title}</p>
              <p className="text-sm text-neutral-600">{step.done ? "Done." : (step.problem ?? step.text)}</p>
            </div>
            <Link
              href={`/elcom/elections/${election.id}/${step.tab}`}
              className={buttonClass(i === current ? "primary" : "secondary", "min-h-10 shrink-0 self-center")}
            >
              {step.done ? "Edit" : "Open"}
            </Link>
          </li>
        ))}
        <li className={`flex gap-3 rounded-2xl p-3 ${readiness.data.ready ? "bg-brand-50 ring-1 ring-brand-100" : ""}`}>
          <StepDot state={readiness.data.ready ? "current" : "todo"} n={steps.length + 1} />
          <div className="min-w-0 flex-1">
            <p className="font-semibold text-neutral-950">Schedule</p>
            <p className="text-sm text-neutral-600">
              {readiness.data.ready
                ? "Everything is ready. Use Schedule election above: voting then opens and closes on time by itself."
                : "Available once the steps above are done."}
            </p>
          </div>
        </li>
      </ol>
    </Card>
  );
}

function StepDot({ state, n }: { state: "done" | "current" | "todo"; n: number }) {
  if (state === "done") {
    return (
      <span className="grid size-9 shrink-0 place-items-center rounded-full bg-brand-500 text-white" aria-label="Done">
        <svg viewBox="0 0 20 20" className="size-4" fill="none" stroke="currentColor" strokeWidth="2.6" aria-hidden>
          <path d="M4.5 10.5l3.5 3.5 7.5-8" strokeLinecap="round" strokeLinejoin="round" />
        </svg>
      </span>
    );
  }
  return (
    <span
      className={`grid size-9 shrink-0 place-items-center rounded-full text-sm font-semibold ${
        state === "current" ? "bg-neutral-900 text-white" : "bg-neutral-100 text-neutral-600"
      }`}
    >
      {n}
    </span>
  );
}
