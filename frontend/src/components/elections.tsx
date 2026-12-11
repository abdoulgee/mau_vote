"use client";

import Image from "next/image";
import { useState } from "react";

import type { ElectionStatus } from "@/lib/api";
import { formatDateTime, STATUS_LABELS } from "@/lib/format";

import { Badge } from "./ui";

const STATUS_TONES: Record<ElectionStatus, "green" | "gray" | "red" | "amber" | "blue"> = {
  DRAFT: "gray",
  SCHEDULED: "blue",
  OPEN: "green",
  CLOSED: "amber",
  RESULTS_PENDING: "amber",
  RESULTS_VERIFIED: "amber",
  PUBLISHED: "green",
  ARCHIVED: "gray",
  CANCELLED: "red",
};

export function StatusBadge({ status }: { status: ElectionStatus }) {
  return <Badge tone={STATUS_TONES[status]}>{STATUS_LABELS[status] ?? status}</Badge>;
}

export function StatusLabel({ status }: { status: ElectionStatus }) {
  return <>{STATUS_LABELS[status] ?? status}</>;
}

export function VotingWindow({ opensAt, closesAt }: { opensAt?: string | null; closesAt?: string | null }) {
  // No times are set in advance: the ELCOM starts and ends voting by hand.
  if (!opensAt) return <span>Not started yet</span>;
  if (!closesAt) {
    return (
      <span>
        Started {formatDateTime(opensAt)} <span className="opacity-70">WAT</span>
      </span>
    );
  }
  return (
    <span>
      {formatDateTime(opensAt)} – {formatDateTime(closesAt)} <span className="opacity-70">WAT</span>
    </span>
  );
}

export function Avatar({
  name,
  photoUrl,
  size = 56,
  onInk = false,
}: {
  name: string;
  photoUrl?: string | null;
  size?: number;
  /** On a black row inside a coloured card. */
  onInk?: boolean;
}) {
  const initials = name
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((part) => part[0]?.toUpperCase())
    .join("");
  if (photoUrl) {
    return (
      <Image
        src={photoUrl}
        alt={`Photo of ${name}`}
        width={size}
        height={size}
        unoptimized
        className="shrink-0 rounded-full object-cover shadow-[0_0_0_1px_color-mix(in_srgb,var(--color-neutral-950)_8%,transparent)]"
        style={{ width: size, height: size }}
      />
    );
  }
  return (
    <span
      aria-hidden
      // Initials on a quiet surface: no colour, so no colour is mistaken for meaning.
      className={`flex shrink-0 items-center justify-center rounded-full font-display font-semibold ${
        onInk ? "bg-white/12 text-white" : "bg-current/[0.09]"
      }`}
      style={{ width: size, height: size, fontSize: Math.round(size / 3.4) }}
    >
      {initials}
    </span>
  );
}

type BallotCandidate = {
  id: string;
  full_name: string;
  ballot_name?: string | null;
  level?: string | null;
  photo_url?: string | null;
  manifesto?: string | null;
  matric?: string | null;
};

type BallotPosition = {
  id: string;
  title: string;
  description?: string | null;
  max_selections: number;
  candidates: BallotCandidate[];
};

function Manifesto({ text, onInk = false }: { text: string; onInk?: boolean }) {
  const [open, setOpen] = useState(false);
  return (
    <div className={`mt-3 text-sm ${onInk ? "text-white/70" : "text-neutral-700"}`}>
      {/* Plain text only — never rendered as HTML. */}
      <p className={open ? "whitespace-pre-line" : "line-clamp-2 whitespace-pre-line"}>{text}</p>
      {text.length > 140 && (
        <button className={`mt-1 min-h-8 text-sm font-semibold ${onInk ? "text-volt" : "text-brand-600"}`} onClick={() => setOpen(!open)}>
          {open ? "Show less" : "Read manifesto"}
        </button>
      )}
    </div>
  );
}

// Position cards cycle through the reference palette (Honestpoll).
const POSITION_TONES = [
  { card: "bg-mint text-ink", chip: "bg-ink/10" },
  { card: "bg-coral text-ink", chip: "bg-ink/10" },
  { card: "bg-citron text-ink", chip: "bg-ink/10" },
  { card: "bg-brand-500 text-white", chip: "bg-white/15" },
];

export function positionTone(index: number) {
  return POSITION_TONES[index % POSITION_TONES.length];
}

/** Read-only ballot: each position a coloured card, its candidates black rows. */
export function BallotView({ positions, showMatric = false }: { positions: BallotPosition[]; showMatric?: boolean }) {
  if (positions.length === 0) {
    return <p className="text-sm text-neutral-600">No positions yet</p>;
  }
  return (
    <div className="grid gap-4 lg:grid-cols-2">
      {positions.map((position, index) => {
        const unopposed = position.candidates.length === 1 && position.max_selections === 1;
        const tone = positionTone(index);
        return (
          <section key={position.id} className={`rounded-[28px] p-4 sm:p-5 ${tone.card}`}>
            <div className="flex flex-wrap items-center justify-between gap-2 px-1">
              <span className={`rounded-full px-2.5 py-1 text-xs font-semibold ${tone.chip}`}>
                {unopposed
                  ? "Unopposed: Yes or No"
                  : position.max_selections > 1
                    ? `${position.max_selections} seats`
                    : `${position.candidates.length} candidates`}
              </span>
            </div>
            <h3 className="mt-3 px-1 font-display text-[1.5rem] leading-tight font-semibold tracking-[-0.03em]">{position.title}</h3>
            {position.description && <p className="mt-1 px-1 text-sm font-medium opacity-75">{position.description}</p>}
            <ul className="mt-4 space-y-2">
              {position.candidates.map((candidate) => (
                <li key={candidate.id} className="rounded-3xl bg-ink p-3 pr-4 text-white">
                  <div className="flex items-center gap-3">
                    <Avatar name={candidate.full_name} photoUrl={candidate.photo_url} size={44} onInk />
                    <div className="min-w-0">
                      <p className="font-semibold">
                        {candidate.full_name}
                        {candidate.ballot_name && <span className="font-normal text-white/60"> “{candidate.ballot_name}”</span>}
                      </p>
                      <p className="text-[0.8125rem] text-white/55">
                        {[candidate.level && `${candidate.level} level`, showMatric && candidate.matric].filter(Boolean).join(" · ")}
                      </p>
                    </div>
                  </div>
                  {candidate.manifesto && (
                    <div className="px-1">
                      <Manifesto text={candidate.manifesto} onInk />
                    </div>
                  )}
                </li>
              ))}
            </ul>
          </section>
        );
      })}
    </div>
  );
}
