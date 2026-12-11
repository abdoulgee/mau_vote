"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useParams } from "next/navigation";

import { VotingWindow } from "@/components/elections";
import { LifecycleActions } from "@/components/lifecycle-actions";
import { TurnoutCard } from "@/components/turnout-card";
import { Card, CopyField, DetailList, Loading, buttonClass } from "@/components/ui";
import { Icon } from "@/components/icons";
import { api, type ElectionDetail, type FormOut, type ReadinessOut } from "@/lib/api";
import { useElection } from "@/lib/elections";
import { formatDateTime, MODE_LABELS } from "@/lib/format";


export default function ElectionOverviewPage() {
  const { id } = useParams<{ id: string }>();
  const election = useElection("elcom", id);
  // Same query as the setup steps below (shared cache, one request).
  const readiness = useQuery({
    queryKey: ["elcom", "readiness", id, election.data?.version],
    queryFn: () => api<ReadinessOut>(`/elcom/elections/${id}/readiness`),
    enabled: election.data?.status === "DRAFT",
  });
  if (!election.data) return <Loading />;
  const e = election.data;

  return (
    <div className="grid gap-6 xl:grid-cols-[2fr_1fr]">
      <div className="space-y-6">
        {e.status === "DRAFT" && <Readiness election={e} />}
        <Card title="What you can do now">
          <LifecycleActions election={e} area="elcom" notReady={e.status === "DRAFT" && readiness.data?.ready === false} />
          {(e.allowed_actions.includes("verify") || e.allowed_actions.includes("publish")) && (
            <Link
              href={`/elcom/elections/${e.id}/results`}
              className={buttonClass("primary", "mt-3 w-full sm:w-auto")}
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
          <DetailList
            items={[
              { label: "Voting mode", value: e.voting_mode ? MODE_LABELS[e.voting_mode] : "Not chosen" },
              { label: "Voting", value: <span className="tabular-nums"><VotingWindow opensAt={e.opens_at} closesAt={e.closes_at} /></span> },
              { label: "Ballot", value: `${e.positions_count} positions, ${e.candidates_count} candidates` },
              { label: "Matric codes", value: <span className="font-mono">{e.accepted_codes.join(", ")}</span> },
            ]}
          />
        </Card>
      </div>

      <div className="space-y-6">
        {e.voting_mode === "REGISTRY" && ["DRAFT", "SCHEDULED"].includes(e.status) && <RegistrationLink election={e} />}
        {e.status !== "DRAFT" && (
          <Card title="Public page" description="Share this link with students">
            <CopyField
              value={`${typeof window === "undefined" ? "" : window.location.origin}${e.public_path}`}
              label="Public election link"
            />
          </Card>
        )}
        <Card title="Timeline">
          <ol className="relative space-y-4 text-sm before:absolute before:top-2 before:bottom-2 before:left-[3px] before:w-px before:bg-neutral-950/[0.1]">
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

function RegistrationLink({ election }: { election: ElectionDetail }) {
  const form = useQuery({
    queryKey: ["elcom", "voter-form", election.id],
    queryFn: () => api<FormOut>(`/elcom/elections/${election.id}/voter-form`),
  });
  const origin = typeof window === "undefined" ? "" : window.location.origin;
  return (
    <Card
      title="Registration link"
      description={form.data?.accepting ? "Students can register now." : "Registration is closed."}
      actions={
        <Link href={`/elcom/elections/${election.id}/voter-form`} className={buttonClass("ghost", "min-h-9")}>
          Manage
        </Link>
      }
    >
      <CopyField value={`${origin}/e/${election.slug}/register`} label="Registration link" />
    </Card>
  );
}

function TimelineItem({ label, at, note }: { label: string; at?: string | null; note?: string | null }) {
  if (!at) return null;
  return (
    <li className="relative pl-5">
      <span aria-hidden className="absolute top-1.5 left-0 size-[7px] rounded-full bg-neutral-400 ring-4 ring-surface" />
      <p className="text-neutral-950">{label}</p>
      <p className="text-[0.8125rem] tabular-nums text-neutral-500">{formatDateTime(at)}</p>
      {note && <p className="mt-0.5 text-neutral-600">“{note}”</p>}
    </li>
  );
}

// Readiness checks, grouped into the steps an ELCOM follows to set up an election.
const STEPS = [
  { title: "Ballot", text: "Positions and their candidates.", tab: "ballot", codes: ["positions", "candidates", "seats"] },
  {
    title: "Voting rules",
    text: "Voting mode and accepted matric codes.",
    tab: "settings",
    codes: ["voting_mode", "open_mode_ack", "matric_pattern"],
  },
  { title: "Registration", text: "The form students fill in. It is open from the start.", tab: "voter-form", codes: ["registration_window"] },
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
    <Card title="Set up your election" description="Finish each step, then schedule. Only the registration link works before you schedule.">
      <ol className="-mx-2 space-y-1">
        {steps.map((step, i) => (
          <li key={step.title} className={`flex items-center gap-3 rounded-2xl p-2.5 ${i === current ? "bg-neutral-50 shadow-[inset_0_0_0_1px_color-mix(in_srgb,var(--color-neutral-950)_7%,transparent)]" : ""}`}>
            <StepDot state={step.done ? "done" : i === current ? "current" : "todo"} n={i + 1} />
            <div className="min-w-0 flex-1">
              <p className="font-medium text-neutral-950">{step.title}</p>
              <p className="text-[0.8125rem] text-neutral-600">{step.done ? "Done" : (step.problem ?? step.text)}</p>
            </div>
            <Link
              href={`/elcom/elections/${election.id}/${step.tab}`}
              className={buttonClass(i === current ? "primary" : step.done ? "ghost" : "secondary", "min-h-10 shrink-0 sm:min-h-9")}
            >
              {step.done ? "Edit" : "Open"}
            </Link>
          </li>
        ))}
        <li className={`flex items-center gap-3 rounded-2xl p-2.5 ${readiness.data.ready ? "bg-neutral-50 shadow-[inset_0_0_0_1px_color-mix(in_srgb,var(--color-neutral-950)_7%,transparent)]" : ""}`}>
          <StepDot state={readiness.data.ready ? "current" : "todo"} n={steps.length + 1} />
          <div className="min-w-0 flex-1">
            <p className="font-medium text-neutral-950">Schedule</p>
            <p className="text-[0.8125rem] text-neutral-600">
              {readiness.data.ready
                ? "Everything is ready. Schedule to make the election public, then press Start voting when it is time."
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
      <span className="grid size-8 shrink-0 place-items-center rounded-full bg-neutral-900 text-white" aria-label="Done">
        <Icon name="check" className="size-4" />
      </span>
    );
  }
  return (
    <span
      className={`grid size-8 shrink-0 place-items-center rounded-full text-sm font-medium tabular-nums ${
        state === "current" ? "bg-surface text-brand-600 shadow-[inset_0_0_0_1.5px_var(--color-brand-500)]" : "bg-neutral-100 text-neutral-500"
      }`}
    >
      {n}
    </span>
  );
}
