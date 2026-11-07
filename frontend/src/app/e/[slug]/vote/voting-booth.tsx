"use client";

import { useMutation, useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useState, type FormEvent } from "react";

import { Avatar } from "@/components/elections";
import { cleanAnswers, FormFields, type Answers } from "@/components/form-fields";
import { Turnstile } from "@/components/turnstile";
import { Alert, Button, Field, Input, Loading } from "@/components/ui";
import { api, ApiError, errorMessage, type BallotOut, type BallotPositionOut, type VotingInfoOut } from "@/lib/api";
import { formatDateTime } from "@/lib/format";

type Pick = { candidateIds: string[]; abstain: boolean; decision: "YES" | "NO" | null };
type Step = { kind: "checkin" } | { kind: "position"; index: number } | { kind: "review" } | { kind: "done" };

const EMPTY: Pick = { candidateIds: [], abstain: false, decision: null };

function isComplete(position: BallotPositionOut, pick: Pick | undefined): boolean {
  if (!pick) return false;
  if (pick.abstain) return true;
  if (position.unopposed) return pick.decision !== null;
  return pick.candidateIds.length > 0;
}

export function VotingBooth() {
  const { slug } = useParams<{ slug: string }>();
  const [step, setStep] = useState<Step>({ kind: "checkin" });
  const [ballot, setBallot] = useState<BallotOut | null>(null);
  const [picks, setPicks] = useState<Record<string, Pick>>({});

  const info = useQuery({
    queryKey: ["public", "voting", slug],
    queryFn: () => api<VotingInfoOut>(`/public/elections/${slug}/voting`),
    retry: false,
  });

  const cast = useMutation({
    mutationFn: () =>
      api<{ status: string }>(`/public/elections/${slug}/ballots`, {
        method: "POST",
        body: {
          selections: ballot!.positions.map((p) => {
            const pick = picks[p.id] ?? EMPTY;
            if (pick.abstain) return { position_id: p.id, abstain: true };
            if (p.unopposed) return { position_id: p.id, decision: pick.decision };
            return { position_id: p.id, candidate_ids: pick.candidateIds };
          }),
        },
      }),
    onSuccess: () => {
      setStep({ kind: "done" });
      setPicks({}); // forget the choices as soon as they are recorded
    },
  });

  if (info.isPending) return <Loading />;
  if (info.isError) {
    return (
      <Alert tone="error" title="Election not found">
        Check the link you were given. <Link href="/" className="underline">All elections</Link>
      </Alert>
    );
  }
  const i = info.data;

  if (step.kind === "done") {
    return (
      <div className="space-y-5 py-10 text-center">
        <div className="mx-auto flex size-16 items-center justify-center rounded-full bg-brand-300 text-3xl text-neutral-950" aria-hidden>
          ✓
        </div>
        <h1 className="text-2xl font-semibold tracking-tight text-neutral-900">Your vote has been recorded</h1>
        <p className="text-neutral-600">
          Thank you for voting in {i.election_title}. Your ballot is stored separately from your identity, so neither the ELCOM nor the
          administrators can see how you voted.
        </p>
        <Link href={`/e/${slug}`} className="inline-block text-sm font-medium text-brand-700 hover:underline">
          Back to the election page
        </Link>
      </div>
    );
  }

  const header = (
    <div className="mb-6">
      <Link href={`/e/${slug}`} className="text-sm text-brand-700 hover:underline">
        ← {i.election_title}
      </Link>
      <p className="mt-2 text-sm text-neutral-600">
        {i.department_name} · {i.management_name} ELCOM
      </p>
    </div>
  );

  if (!i.open) {
    return (
      <>
        {header}
        <Alert tone="info" title="Voting is not open">
          {i.status === "SCHEDULED" && i.opens_at
            ? `Voting opens ${formatDateTime(i.opens_at)}.`
            : "Voting for this election is closed or has not started."}
        </Alert>
      </>
    );
  }

  if (step.kind === "checkin" || !ballot) {
    return (
      <>
        {header}
        <CheckIn
          slug={slug}
          info={i}
          onBallot={(b) => {
            setBallot(b);
            setPicks({});
            setStep({ kind: "position", index: 0 });
          }}
        />
      </>
    );
  }

  const expired = cast.error instanceof ApiError && cast.error.code === "VOTER_SESSION_EXPIRED";

  if (step.kind === "review") {
    return (
      <>
        {header}
        <h1 className="text-2xl font-semibold tracking-tight text-neutral-900">Review your choices</h1>
        <p className="mt-1 text-sm text-neutral-600">Voting as {ballot.voter_name}. Once submitted, your vote cannot be changed.</p>
        <ol className="mt-5 space-y-3">
          {ballot.positions.map((p, index) => {
            const pick = picks[p.id] ?? EMPTY;
            const names = pick.abstain
              ? "Abstained"
              : p.unopposed
                ? `${pick.decision === "YES" ? "Yes" : "No"} — ${p.candidates[0]?.full_name}`
                : p.candidates
                    .filter((c) => pick.candidateIds.includes(c.id))
                    .map((c) => c.ballot_name || c.full_name)
                    .join(", ");
            return (
              <li key={p.id} className="flex items-start justify-between gap-3 rounded-xl bg-white p-4 ring-1 ring-neutral-300/70">
                <div>
                  <p className="text-sm text-neutral-600">{p.title}</p>
                  <p className="font-medium text-neutral-900">{names}</p>
                </div>
                <Button variant="ghost" onClick={() => setStep({ kind: "position", index })}>
                  Change
                </Button>
              </li>
            );
          })}
        </ol>
        <div className="mt-6 space-y-3">
          {cast.isError && (
            <Alert tone="error">
              {errorMessage(cast.error)}
              {expired && (
                <Button className="mt-3" variant="secondary" onClick={() => setStep({ kind: "checkin" })}>
                  Check in again
                </Button>
              )}
            </Alert>
          )}
          <Button className="w-full py-3 text-base" loading={cast.isPending} onClick={() => cast.mutate()}>
            Submit my vote
          </Button>
        </div>
      </>
    );
  }

  const index = step.index;
  const position = ballot.positions[index];
  const pick = picks[position.id] ?? EMPTY;
  const setPick = (next: Pick) => setPicks((all) => ({ ...all, [position.id]: next }));
  const last = index === ballot.positions.length - 1;

  return (
    <>
      {header}
      <p className="text-sm font-medium text-neutral-600">
        Position {index + 1} of {ballot.positions.length}
      </p>
      <div className="mt-1.5 h-2 overflow-hidden rounded-full bg-neutral-300">
        <div className="h-full rounded-r-full bg-brand-500 transition-[width] duration-300" style={{ width: `${((index + 1) / ballot.positions.length) * 100}%` }} />
      </div>
      <h1 className="mt-4 text-2xl font-semibold tracking-tight text-neutral-900">{position.title}</h1>
      {position.description && <p className="mt-1 text-neutral-600">{position.description}</p>}
      <p className="mt-2 text-sm text-neutral-600">
        {position.unopposed
          ? "There is one candidate. Do you want them to take this office?"
          : position.max_selections > 1
            ? `Choose up to ${position.max_selections}.`
            : "Choose one."}
      </p>

      <div className="mt-5 space-y-3" role={position.max_selections > 1 && !position.unopposed ? "group" : "radiogroup"}>
        {position.unopposed ? (
          <>
            <CandidateRow candidate={position.candidates[0]} selected={false} static />
            <div className="grid grid-cols-2 gap-3">
              {(["YES", "NO"] as const).map((d) => (
                <ChoiceButton key={d} selected={pick.decision === d && !pick.abstain} onClick={() => setPick({ ...EMPTY, decision: d })}>
                  {d === "YES" ? "Yes" : "No"}
                </ChoiceButton>
              ))}
            </div>
          </>
        ) : (
          position.candidates.map((c) => {
            const selected = pick.candidateIds.includes(c.id) && !pick.abstain;
            return (
              <CandidateRow
                key={c.id}
                candidate={c}
                selected={selected}
                onClick={() => {
                  if (position.max_selections === 1) setPick({ ...EMPTY, candidateIds: [c.id] });
                  else if (selected) setPick({ ...EMPTY, candidateIds: pick.candidateIds.filter((x) => x !== c.id) });
                  else if (pick.candidateIds.length < position.max_selections)
                    setPick({ ...EMPTY, candidateIds: [...pick.candidateIds, c.id] });
                }}
              />
            );
          })
        )}
        {position.allow_abstain && (
          <ChoiceButton selected={pick.abstain} onClick={() => setPick({ ...EMPTY, abstain: true })}>
            Abstain (skip this position)
          </ChoiceButton>
        )}
      </div>

      <div className="mt-8 flex gap-3">
        <Button
          variant="secondary"
          className="flex-1 py-3"
          onClick={() => setStep(index === 0 ? { kind: "checkin" } : { kind: "position", index: index - 1 })}
        >
          Back
        </Button>
        <Button
          className="flex-1 py-3"
          disabled={!isComplete(position, picks[position.id])}
          onClick={() => setStep(last ? { kind: "review" } : { kind: "position", index: index + 1 })}
        >
          {last ? "Review" : "Next"}
        </Button>
      </div>
    </>
  );
}

function ChoiceButton({ selected, onClick, children }: { selected: boolean; onClick: () => void; children: React.ReactNode }) {
  return (
    <button
      type="button"
      role="radio"
      aria-checked={selected}
      onClick={onClick}
      className={`w-full rounded-lg px-4 py-3 text-left font-medium ring-1 ${
        selected ? "bg-brand-100 text-neutral-950 ring-2 ring-neutral-950" : "bg-white text-neutral-900 ring-neutral-300 hover:ring-neutral-400 active:bg-neutral-50"
      }`}
    >
      {children}
    </button>
  );
}

function CandidateRow({
  candidate,
  selected,
  onClick,
  static: isStatic = false,
}: {
  candidate: BallotPositionOut["candidates"][number];
  selected: boolean;
  onClick?: () => void;
  static?: boolean;
}) {
  const content = (
    <span className="flex items-center gap-3">
      <Avatar name={candidate.full_name} photoUrl={candidate.photo_url} size={52} />
      <span className="min-w-0">
        <span className="block font-medium text-neutral-900">
          {candidate.full_name}
          {candidate.ballot_name && <span className="text-neutral-600"> “{candidate.ballot_name}”</span>}
        </span>
        {candidate.level && <span className="block text-sm text-neutral-600">{candidate.level} level</span>}
      </span>
    </span>
  );
  if (isStatic) return <div className="rounded-xl bg-white p-3 ring-1 ring-neutral-300/70">{content}</div>;
  return (
    <button
      type="button"
      role="radio"
      aria-checked={selected}
      onClick={onClick}
      className={`flex w-full items-center justify-between rounded-lg p-3 text-left ring-1 ${
        selected ? "bg-brand-100 ring-2 ring-neutral-950" : "bg-white ring-neutral-300 hover:ring-neutral-400 active:bg-neutral-50"
      }`}
    >
      {content}
      <span
        aria-hidden
        className={`ml-3 flex size-6 shrink-0 items-center justify-center rounded-full text-sm ${
          selected ? "bg-neutral-950 text-white" : "ring-1 ring-neutral-400"
        }`}
      >
        {selected ? "✓" : ""}
      </span>
    </button>
  );
}

function CheckIn({ slug, info, onBallot }: { slug: string; info: VotingInfoOut; onBallot: (ballot: BallotOut) => void }) {
  const [matric, setMatric] = useState("");
  const [code, setCode] = useState("");
  const [answers, setAnswers] = useState<Answers>({});
  const [human, setHuman] = useState<string | null>(null);
  const registry = info.voting_mode === "REGISTRY";

  const checkIn = useMutation({
    mutationFn: () =>
      api<BallotOut>(`/public/elections/${slug}/check-in`, {
        method: "POST",
        body: registry
          ? { matric, voting_code: code, turnstile_token: human }
          : { answers: cleanAnswers(answers), turnstile_token: human },
      }),
    onSuccess: onBallot,
  });

  function submit(event: FormEvent) {
    event.preventDefault();
    checkIn.mutate();
  }

  const fieldErrors =
    checkIn.error instanceof ApiError ? ((checkIn.error.details.fields as Record<string, string>) ?? {}) : {};

  return (
    <form onSubmit={submit} className="space-y-5" noValidate>
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-neutral-900">Vote</h1>
        <p className="mt-1 text-neutral-600">
          {registry ? "Enter your matric number and the voting code you received when you registered." : "Enter your details to receive your ballot."}
        </p>
      </div>
      {checkIn.isError && <Alert tone="error">{errorMessage(checkIn.error)}</Alert>}
      <div className="space-y-5 rounded-xl bg-white p-5 ring-1 ring-neutral-300/70">
        {registry ? (
          <>
            <Field label="Matric number" htmlFor="v-matric">
              <Input id="v-matric" autoCapitalize="characters" autoComplete="off" value={matric} onChange={(e) => setMatric(e.target.value)} />
            </Field>
            <Field label="Voting code" htmlFor="v-code" hint="Lost it? Ask the ELCOM in person for a new code.">
              <Input id="v-code" className="font-mono uppercase" autoComplete="off" value={code} onChange={(e) => setCode(e.target.value)} />
            </Field>
          </>
        ) : (
          <>
            <FormFields fields={info.fields} answers={answers} errors={fieldErrors} onChange={(k, v) => setAnswers((a) => ({ ...a, [k]: v }))} />
            <p className="text-xs text-neutral-600">
              Only vote with your own matric number. Each matric number can vote once, and voting with someone else&apos;s is electoral fraud.
            </p>
          </>
        )}
        <Turnstile onToken={setHuman} />
        <Button type="submit" className="w-full py-3" loading={checkIn.isPending}>
          Continue to ballot
        </Button>
      </div>
      <p className="text-xs text-neutral-600">
        Your identity is checked only to stop double voting. Your choices are stored separately, with nothing in the platform linking them
        to you.
      </p>
    </form>
  );
}
