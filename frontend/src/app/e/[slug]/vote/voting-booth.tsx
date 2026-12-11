"use client";

import { useMutation, useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useState, type FormEvent } from "react";

import { Avatar, positionTone } from "@/components/elections";
import { cleanAnswers, FormFields, type Answers } from "@/components/form-fields";
import { Icon, InkTick } from "@/components/icons";
import { InkStamp } from "@/components/illustrations";
import { Turnstile } from "@/components/turnstile";
import { Alert, BackLink, Button, Field, Input, Loading, buttonClass } from "@/components/ui";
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
  const [recordedAt, setRecordedAt] = useState("");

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
      setRecordedAt(formatDateTime(new Date()) + " WAT");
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
      <div className="animate-rise pt-6 text-center sm:pt-10">
        <InkStamp className="mx-auto size-24" />
        <h1 className="mt-6 font-display text-[1.875rem] leading-[1.08] font-semibold tracking-[-0.03em] text-neutral-950">Your vote has been recorded</h1>
        <div className="mx-auto mt-8 max-w-sm rounded-[28px] bg-brand-500 p-6 text-left text-white">
          <p className="text-xs font-medium text-white/70">Election</p>
          <p className="mt-0.5 font-display text-lg leading-tight font-semibold">{i.election_title}</p>
          <p className="mt-4 text-xs font-medium text-white/70">Recorded</p>
          <p className="mt-0.5 font-semibold tabular-nums">{recordedAt}</p>
          <p className="mt-5 rounded-3xl bg-white/12 p-4 text-sm text-white/85">
            Thank you for voting. Your ballot is stored separately from your identity, so neither the ELCOM nor the administrators can see how
            you voted.
          </p>
        </div>
        <Link href={`/e/${slug}`} className={buttonClass("secondary", "mt-6")}>
          Back to the election page
        </Link>
      </div>
    );
  }

  const header = (
    <div className="mb-6 sm:mb-8">
      <BackLink href={`/e/${slug}`}>{i.election_title}</BackLink>
      <p className="mt-1 text-[0.8125rem] text-neutral-500">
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
            : i.status === "SCHEDULED"
              ? "Voting has not started yet. Your ELCOM will open it; check back then."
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
        <h1 className="font-display text-[1.875rem] leading-[1.08] font-semibold tracking-[-0.03em] text-neutral-950">Review your choices</h1>
        <p className="mt-1.5 text-[0.9375rem] text-neutral-600">
          Voting as <span className="text-neutral-950">{ballot.voter_name}</span>. Once submitted, your vote cannot be changed.
        </p>
        <ol className="mt-6 space-y-2">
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
              <li key={p.id} className="flex items-center justify-between gap-3 rounded-[28px] bg-surface py-3 pr-3 pl-3 shadow-card">
                <div className="flex min-w-0 items-center gap-3">
                  <span
                    aria-hidden
                    className={`grid size-10 shrink-0 place-items-center rounded-full ${pick.abstain ? "bg-neutral-950/[0.07] text-neutral-500" : "bg-volt text-ink"}`}
                  >
                    {pick.abstain ? <span className="text-lg leading-none">–</span> : <InkTick className="size-[18px]" />}
                  </span>
                  <div className="min-w-0">
                    <p className="text-[0.8125rem] text-neutral-500">{p.title}</p>
                    <p className={pick.abstain ? "text-neutral-600" : "font-semibold text-neutral-950"}>{names}</p>
                  </div>
                </div>
                <Button variant="secondary" className="min-h-10 shrink-0 px-4 sm:min-h-10" onClick={() => setStep({ kind: "position", index })}>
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
          <Button className="min-h-14 w-full text-base sm:min-h-14 sm:text-base" loading={cast.isPending} onClick={() => cast.mutate()}>
            Submit my vote
          </Button>
          <Button variant="ghost" className="w-full" onClick={() => setStep({ kind: "position", index: ballot.positions.length - 1 })}>
            Back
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

  const total = ballot.positions.length;
  const tone = positionTone(index);
  return (
    <>
      {header}
      <div className="flex gap-1.5" aria-hidden>
        {ballot.positions.map((p, n) => (
          <span key={p.id} className={`h-1.5 flex-1 rounded-full transition-colors duration-300 ${n <= index ? "bg-volt" : "bg-neutral-950/[0.1]"}`} />
        ))}
      </div>
      {/* The position as a coloured card (Honestpoll). */}
      <div className={`mt-5 rounded-[28px] p-5 sm:p-6 ${tone.card}`}>
        <div className="flex flex-wrap items-center justify-between gap-2">
          <p className={`rounded-full px-2.5 py-1 text-xs font-semibold ${tone.chip}`}>
            Position {index + 1} of {total}
          </p>
          <p className="text-xs font-semibold opacity-70">
            {position.unopposed ? "Yes or No" : position.max_selections > 1 ? `Up to ${position.max_selections}` : "Choose one"}
          </p>
        </div>
        <h1 className="mt-6 font-display text-[2rem] leading-[1.05] font-semibold tracking-[-0.035em]">{position.title}</h1>
        {position.description && <p className="mt-1 font-medium opacity-75">{position.description}</p>}
        <p className="mt-2 text-[0.9375rem] font-medium opacity-75">
          {position.unopposed
            ? "There is one candidate. Do you want them to take this office?"
            : position.max_selections > 1
              ? `Choose up to ${position.max_selections} candidates.`
              : "Choose one candidate."}
        </p>
      </div>

      <div className="mt-3 space-y-2" role={position.max_selections > 1 && !position.unopposed ? "group" : "radiogroup"}>
        {position.unopposed ? (
          <>
            <CandidateRow candidate={position.candidates[0]} selected={false} static />
            <div className="grid grid-cols-2 gap-2">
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
          <ChoiceButton selected={pick.abstain} onClick={() => setPick({ ...EMPTY, abstain: true })} quiet>
            Abstain <span className="font-medium opacity-60">· skip this position</span>
          </ChoiceButton>
        )}
      </div>

      {/* Phones: Back and Next stay in reach below a long list of candidates. */}
      <div className="sticky bottom-0 -mx-4 mt-8 flex gap-2 bg-gradient-to-t from-neutral-100 from-60% px-4 pt-6 pb-[max(1rem,env(safe-area-inset-bottom))] sm:static sm:mx-0 sm:bg-none sm:p-0">
        <Button
          variant="secondary"
          className="min-h-14 flex-1 sm:min-h-12"
          onClick={() => setStep(index === 0 ? { kind: "checkin" } : { kind: "position", index: index - 1 })}
        >
          Back
        </Button>
        <Button
          variant="light"
          className="min-h-14 flex-[2] sm:min-h-12"
          disabled={!isComplete(position, picks[position.id])}
          onClick={() => setStep(last ? { kind: "review" } : { kind: "position", index: index + 1 })}
        >
          {last ? "Review" : "Next"}
        </Button>
      </div>
    </>
  );
}

/** The round mark on each option: empty ring, or a black disc with a lime tick. */
function MarkBox({ selected }: { selected: boolean }) {
  return (
    <span
      aria-hidden
      className={`grid size-9 shrink-0 place-items-center rounded-full transition-colors ${
        selected ? "bg-ink text-volt" : "shadow-[inset_0_0_0_1.5px_color-mix(in_srgb,var(--color-neutral-950)_22%,transparent)]"
      }`}
    >
      {selected && <InkTick className="size-[18px] animate-rise [animation-duration:220ms]" />}
    </span>
  );
}

// Options are surface rows; the chosen one fills lime (PingPoll's "Yes!").
const OPTION =
  "flex w-full items-center justify-between gap-3 rounded-[28px] text-left transition-[background-color,color,box-shadow,transform] duration-150 active:scale-[0.985]";
const OPTION_IDLE = "bg-surface text-neutral-950 shadow-card hover:bg-neutral-50";
const OPTION_ON = "bg-volt text-ink";

function ChoiceButton({
  selected,
  onClick,
  quiet = false,
  children,
}: {
  selected: boolean;
  onClick: () => void;
  quiet?: boolean;
  children: React.ReactNode;
}) {
  return (
    <button
      type="button"
      role="radio"
      aria-checked={selected}
      onClick={onClick}
      className={`${OPTION} min-h-16 py-3 pr-3 pl-5 font-semibold ${selected ? OPTION_ON : quiet ? `${OPTION_IDLE} opacity-90` : OPTION_IDLE}`}
    >
      <span>{children}</span>
      <MarkBox selected={selected} />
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
    <span className="flex min-w-0 items-center gap-3">
      <Avatar name={candidate.full_name} photoUrl={candidate.photo_url} size={52} />
      <span className="min-w-0">
        <span className="block font-semibold">
          {candidate.full_name}
          {candidate.ballot_name && <span className="font-normal opacity-70"> “{candidate.ballot_name}”</span>}
        </span>
        {candidate.level && <span className="block text-sm opacity-65">{candidate.level} level</span>}
      </span>
    </span>
  );
  if (isStatic) return <div className="rounded-[28px] bg-surface p-2.5 text-neutral-950 shadow-card">{content}</div>;
  return (
    <button
      type="button"
      role="radio"
      aria-checked={selected}
      onClick={onClick}
      className={`${OPTION} p-2.5 pr-3 ${selected ? OPTION_ON : OPTION_IDLE}`}
    >
      {content}
      <MarkBox selected={selected} />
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
        <h1 className="font-display text-[1.875rem] leading-[1.08] font-semibold tracking-[-0.03em] text-neutral-950">Check in to vote</h1>
        <p className="mt-1.5 text-[0.9375rem] text-neutral-600">
          {registry ? "Enter your matric number and the voting code you received when you registered." : "Enter your details to receive your ballot."}
        </p>
      </div>
      {checkIn.isError && <Alert tone="error">{errorMessage(checkIn.error)}</Alert>}
      <div className="space-y-5 rounded-[28px] bg-surface p-5 shadow-card sm:p-6">
        {registry ? (
          <>
            <Field label="Matric number" htmlFor="v-matric">
              <Input id="v-matric" autoCapitalize="characters" autoComplete="off" value={matric} onChange={(e) => setMatric(e.target.value)} />
            </Field>
            <Field label="Voting code" htmlFor="v-code" hint="Lost it? Ask the ELCOM in person for a new code.">
              <Input id="v-code" className="font-mono tracking-[0.04em] uppercase" autoComplete="off" value={code} onChange={(e) => setCode(e.target.value)} />
            </Field>
          </>
        ) : (
          <>
            <FormFields fields={info.fields} answers={answers} errors={fieldErrors} onChange={(k, v) => setAnswers((a) => ({ ...a, [k]: v }))} />
            <p className="text-[0.8125rem] text-neutral-600">
              Only vote with your own matric number. Each matric number can vote once, and voting with someone else&apos;s is electoral fraud.
            </p>
          </>
        )}
        <Turnstile onToken={setHuman} />
        <Button type="submit" variant="light" className="min-h-14 w-full text-base sm:min-h-12" loading={checkIn.isPending}>
          Continue to ballot
        </Button>
      </div>
      <p className="flex gap-2 text-[0.8125rem] text-neutral-600">
        <Icon name="lock" className="mt-px size-4 shrink-0 text-neutral-500" />
        Your identity is checked only to stop double voting. Your choices are stored separately, with nothing in the platform linking them
        to you.
      </p>
    </form>
  );
}
