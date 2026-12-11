"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useParams } from "next/navigation";

import { BallotView, StatusLabel, VotingWindow } from "@/components/elections";
import { Icon } from "@/components/icons";
import { Alert, Wordmark, buttonClass } from "@/components/ui";
import { api, ApiError, type PublicElectionDetail, type PublicFormOut } from "@/lib/api";
import { PublicElectionSkeleton } from "@/components/skeletons";

const STATUS_MESSAGE: Record<string, string> = {
  SCHEDULED: "Voting has not started yet",
  OPEN: "Voting is open",
  CLOSED: "Voting has closed. Results will be published after the ELCOM verifies them.",
  RESULTS_PENDING: "Voting has closed. Results are being prepared.",
  RESULTS_VERIFIED: "Results are verified and will be published shortly",
  PUBLISHED: "Results are published",
  CANCELLED: "This election was cancelled",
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
      <div className="flex h-12 items-center justify-between gap-3">
        <Link href="/" aria-label="MAU VOTE: all elections" className="rounded-md">
          <Wordmark />
        </Link>
        <Link
          href={`/history/${e.department_code}`}
          className={buttonClass("secondary", "min-h-10 px-4 sm:min-h-10")}
        >
          Past elections
        </Link>
      </div>

      {/* The election at a glance: the electric-blue hero card (PingPoll). */}
      <header className="mt-6 animate-rise rounded-[32px] bg-brand-500 p-5 text-white sm:mt-8 sm:p-8">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <span className="inline-flex items-center gap-2 rounded-full bg-white/15 py-1 pr-3 pl-1 text-xs font-semibold">
            <span className="grid h-6 min-w-6 place-items-center rounded-full bg-volt px-1.5 font-display text-[0.625rem] text-ink">
              {e.department_code}
            </span>
            {e.management_name} ELCOM
          </span>
          {e.status === "OPEN" ? (
            <span className="inline-flex items-center gap-1.5 rounded-full bg-volt px-2.5 py-1 text-xs leading-none font-semibold text-ink">
              <span className="size-1.5 rounded-full bg-ink" />
              Voting open
            </span>
          ) : (
            <span className="rounded-full bg-white px-2.5 py-1 text-xs leading-none font-semibold text-ink">
              <StatusLabel status={e.status} />
            </span>
          )}
        </div>
        <h1 className="mt-8 font-display text-[2rem] leading-[1.05] font-semibold tracking-[-0.035em] sm:text-[2.75rem]">{e.title}</h1>
        <p className="mt-2 text-white/75">{e.department_name}</p>
        <div className="mt-6 grid grid-cols-2 gap-2 sm:grid-cols-[1fr_1fr_2fr]">
          <div className="rounded-3xl bg-white/12 px-4 py-3">
            <p className="text-xs font-medium text-white/70">Positions</p>
            <p className="mt-1 font-display text-2xl leading-none font-semibold tabular-nums">{e.positions.length}</p>
          </div>
          <div className="rounded-3xl bg-white/12 px-4 py-3">
            <p className="text-xs font-medium text-white/70">Candidates</p>
            <p className="mt-1 font-display text-2xl leading-none font-semibold tabular-nums">{candidateCount}</p>
          </div>
          <div className="col-span-2 rounded-3xl bg-white/12 px-4 py-3 sm:col-span-1">
            <p className="text-xs font-medium text-white/70">Voting</p>
            <p className="mt-1 text-sm font-semibold tabular-nums">
              <VotingWindow opensAt={e.opens_at} closesAt={e.closes_at} />
            </p>
          </div>
        </div>
        {cta && (
          <Link href={cta.href} className={buttonClass("light", "mt-6 hidden w-full text-base sm:flex sm:min-h-14 sm:text-base")}>
            {cta.label}
            <Icon name="arrow" className="size-[18px]" />
          </Link>
        )}
      </header>
      {e.description && <p className="mt-6 max-w-2xl whitespace-pre-line text-neutral-700">{e.description}</p>}

      {cta && (
        /* Phones: the main action stays in reach while students scroll the candidates. */
        <div className="fixed inset-x-0 bottom-0 z-20 px-4 pt-3 pb-[max(1rem,env(safe-area-inset-bottom))] sm:hidden print:hidden">
          <Link href={cta.href} className={buttonClass("light", "min-h-14 w-full text-base shadow-[0_12px_32px_rgb(0_0_0/0.6)]")}>
            {cta.label}
            <Icon name="arrow" className="size-[18px]" />
          </Link>
        </div>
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

      <section className="mt-12">
        <h2 className="mb-5 font-display text-[1.75rem] leading-tight font-semibold tracking-[-0.03em] text-neutral-950">Candidates</h2>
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
        <Link href={`/e/${slug}/register`} className={buttonClass("primary", "min-h-14 text-base sm:min-h-12")}>
          Register to vote
        </Link>
      )}
      <Link href={`/e/${slug}/status`} className={buttonClass("secondary", "min-h-14 sm:min-h-12")}>
        Check registration status
      </Link>
    </div>
  );
}
