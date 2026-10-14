"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useParams } from "next/navigation";

import { BallotView, StatusBadge, VotingWindow } from "@/components/elections";
import { Alert, Loading } from "@/components/ui";
import { api, ApiError, type PublicElectionDetail, type PublicFormOut } from "@/lib/api";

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

  if (election.isPending) return <Loading />;
  if (election.isError) {
    return (
      <Alert tone="error" title="Election not found">
        Check the link you were given. <Link href="/" className="underline">See all elections</Link>.
      </Alert>
    );
  }
  const e = election.data;

  return (
    <>
      <Link href="/" className="text-sm text-emerald-700 hover:underline">
        ← MAU VOTE
      </Link>
      <p className="mt-4 text-sm font-medium text-slate-500">
        {e.department_name} ({e.department_code}) · {e.management_name} ELCOM ·{" "}
        <Link href={`/history/${e.department_code}`} className="text-emerald-700 hover:underline">
          past elections
        </Link>
      </p>
      <div className="mt-1 flex flex-wrap items-center gap-3">
        <h1 className="text-3xl font-semibold tracking-tight text-slate-900">{e.title}</h1>
        <StatusBadge status={e.status} />
      </div>
      <p className="mt-2 text-sm text-slate-600">
        <VotingWindow opensAt={e.opens_at} closesAt={e.closes_at} />
      </p>
      {e.description && <p className="mt-4 whitespace-pre-line text-slate-700">{e.description}</p>}

      {e.status === "OPEN" && (
        <div className="mt-6">
          <Link
            href={`/e/${slug}/vote`}
            className="inline-flex w-full justify-center rounded-md bg-emerald-700 px-5 py-3 text-base font-semibold text-white hover:bg-emerald-800 sm:w-auto"
          >
            Vote now
          </Link>
        </div>
      )}
      {(e.status === "PUBLISHED" || e.status === "ARCHIVED") && (
        <div className="mt-6">
          <Link
            href={`/e/${slug}/results`}
            className="inline-flex w-full justify-center rounded-md bg-emerald-700 px-5 py-3 text-base font-semibold text-white hover:bg-emerald-800 sm:w-auto"
          >
            View results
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

      <section className="mt-8">
        <h2 className="mb-4 text-xl font-semibold text-slate-900">Candidates</h2>
        <BallotView positions={e.positions} />
      </section>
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
    <div className="mt-6 flex flex-wrap gap-3">
      {form.data.accepting && (
        <Link
          href={`/e/${slug}/register`}
          className="inline-flex rounded-md bg-emerald-700 px-4 py-2 text-sm font-medium text-white hover:bg-emerald-800"
        >
          Register to vote
        </Link>
      )}
      <Link
        href={`/e/${slug}/status`}
        className="inline-flex rounded-md px-4 py-2 text-sm font-medium text-emerald-800 ring-1 ring-emerald-600 hover:bg-emerald-50"
      >
        Check registration status
      </Link>
    </div>
  );
}
