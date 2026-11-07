"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useParams } from "next/navigation";

import { BallotView, StatusBadge, VotingWindow } from "@/components/elections";
import { Alert, Wordmark, buttonClass } from "@/components/ui";
import { api, ApiError, type PublicElectionDetail, type PublicFormOut } from "@/lib/api";
import { PublicElectionSkeleton } from "@/components/skeletons";

const STATUS_MESSAGE: Record<string, string> = {
  SCHEDULED: "Voting has not started yet.",
  OPEN: "Voting is open.",
  CLOSED: "Voting has closed. Results will be published after the ELCOM verifies them.",
  RESULTS_PENDING: "Voting has closed. Results are being prepared.",
  RESULTS_VERIFIED: "Results have been verified and will be published shortly.",
  PUBLISHED: "Results have been published.",
  CANCELLED: "This election was cancelled.",
};

export function PublicElection() {
  const { slug } = useParams<{ slug: string }>();
  const election = useQuery({
    queryKey: ["public", "election", slug],
    queryFn: () => api<PublicElectionDetail>(`/public/elections/${slug}`),
    retry: (count, error) => !(error instanceof ApiError && error.status === 404) && count < 2,
  });

  if (election.isPending) return <PublicElectionSkeleton />;
  if (election.isError) {
    return (
      <Alert tone="error" title="Election not found">
        Check the link you were given. <Link href="/" className="underline">See all elections</Link>.
      </Alert>
    );
  }
  const e = election.data;
  const cta =
    e.status === "OPEN"
      ? { href: `/e/${slug}/vote`, label: "Vote now" }
      : e.status === "PUBLISHED" || e.status === "ARCHIVED"
        ? { href: `/e/${slug}/results`, label: "View results" }
        : null;

  const candidateCount = e.positions.reduce((sum, p) => sum + p.candidates.length, 0);

  return (
    <>
      <div className="flex items-center justify-between gap-3">
        <Link href="/" aria-label="MAU VOTE: all elections">
          <Wordmark />
        </Link>
        <Link href={`/history/${e.department_code}`} className="text-sm font-medium text-brand-500 hover:underline">
          Past elections
        </Link>
      </div>
      {/* Feature card in the reference style: the election at a glance, on royal blue. */}
      <section className="relative mt-5 overflow-hidden rounded-3xl bg-brand-500 p-5 text-white sm:p-7">
        <span aria-hidden className="absolute -top-16 -right-12 size-48 rounded-full bg-white/10" />
        <span aria-hidden className="absolute -right-6 -bottom-20 size-40 rounded-full bg-white/[0.07]" />
        <p className="relative text-sm font-medium text-brand-100">
          {e.department_name} ({e.department_code}) · {e.management_name} ELCOM
        </p>
        <h1 className="relative mt-1 text-2xl font-semibold tracking-tight sm:text-3xl">{e.title}</h1>
        <p className="relative mt-2 text-sm text-brand-100">
          <VotingWindow opensAt={e.opens_at} closesAt={e.closes_at} />
        </p>
        <div className="relative mt-5 flex flex-wrap items-center gap-2 text-sm">
          <StatusBadge status={e.status} />
          <span className="rounded-full bg-white/15 px-2.5 py-0.5 text-xs font-medium">
            {e.positions.length} {e.positions.length === 1 ? "position" : "positions"}
          </span>
          <span className="rounded-full bg-white/15 px-2.5 py-0.5 text-xs font-medium">
            {candidateCount} {candidateCount === 1 ? "candidate" : "candidates"}
          </span>
        </div>
      </section>
      {e.description && <p className="mt-4 whitespace-pre-line text-neutral-700">{e.description}</p>}

      {cta && (
        <>
          <div className="mt-6 hidden sm:block">
            <Link href={cta.href} className={buttonClass("primary", "text-base font-semibold sm:min-h-11 sm:px-5")}>
              {cta.label}
            </Link>
          </div>
          {/* Phones: the main action stays in reach while students scroll the candidates. */}
          <div className="fixed inset-x-0 bottom-0 z-20 border-t border-neutral-300 bg-white/95 px-4 pt-3 pb-[max(0.75rem,env(safe-area-inset-bottom))] backdrop-blur sm:hidden print:hidden">
            <Link href={cta.href} className={buttonClass("primary", "min-h-12 w-full text-base font-semibold")}>
              {cta.label}
            </Link>
          </div>
        </>
      )}
      {e.voting_mode === "REGISTRY" && !["PUBLISHED", "ARCHIVED", "CANCELLED"].includes(e.status) && (
        <RegistrationLinks slug={slug} />
      )}

      <div className="mt-6">
        <Alert tone={e.status === "CANCELLED" ? "error" : "info"} title={STATUS_MESSAGE[e.status]}>
          {e.status === "CANCELLED" && e.cancel_reason}
          {e.status === "OPEN" && e.voting_mode === "REGISTRY" && "You need the voting code you received when you registered."}
        </Alert>
      </div>

      <section className="mt-8">
        <h2 className="mb-3 text-lg font-semibold text-neutral-950">Candidates</h2>
        <BallotView positions={e.positions} />
      </section>
      {cta && <div className="h-20 sm:hidden" aria-hidden />}
    </>
  );
}

function RegistrationLinks({ slug }: { slug: string }) {
  const form = useQuery({
    queryKey: ["public", "registration-form", slug],
    queryFn: () => api<PublicFormOut>(`/public/elections/${slug}/registration-form`),
    retry: false,
  });
  if (!form.data) return null;
  return (
    <div className="mt-6 grid gap-3 sm:flex sm:flex-wrap">
      {form.data.accepting && (
        <Link href={`/e/${slug}/register`} className={buttonClass("primary", "min-h-12 text-base font-semibold sm:min-h-9 sm:text-sm")}>
          Register to vote
        </Link>
      )}
      <Link href={`/e/${slug}/status`} className={buttonClass("secondary")}>
        Check registration status
      </Link>
    </div>
  );
}
