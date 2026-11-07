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

export function VotingWindow({ opensAt, closesAt }: { opensAt?: string | null; closesAt?: string | null }) {
  if (!opensAt || !closesAt) return <span className="opacity-75">Not scheduled</span>;
  return (
    <span>
      {formatDateTime(opensAt)} – {formatDateTime(closesAt)} <span className="opacity-75">(WAT)</span>
    </span>
  );
}

// Soft tints for initials avatars, picked from the name so a person keeps
// their colour everywhere. Decorative only: the initials carry the identity.
const AVATAR_TINTS = [
  "bg-brand-100 text-brand-800",
  "bg-amber-100 text-amber-900",
  "bg-emerald-100 text-emerald-900",
  "bg-rose-100 text-rose-900",
  "bg-sky-100 text-sky-900",
  "bg-violet-100 text-violet-900",
];

function tintFor(name: string): string {
  let hash = 0;
  for (const ch of name) hash = (hash * 31 + ch.charCodeAt(0)) >>> 0;
  return AVATAR_TINTS[hash % AVATAR_TINTS.length];
}

export function Avatar({ name, photoUrl, size = 56 }: { name: string; photoUrl?: string | null; size?: number }) {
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
        className="shrink-0 rounded-full object-cover shadow-card"
        style={{ width: size, height: size }}
      />
    );
  }
  return (
    <span
      aria-hidden
      className={`flex shrink-0 items-center justify-center rounded-full font-semibold ${tintFor(name)}`}
      style={{ width: size, height: size, fontSize: size / 2.8 }}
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

function Manifesto({ text }: { text: string }) {
  const [open, setOpen] = useState(false);
  return (
    <div className="mt-2 text-sm text-neutral-700">
      {/* Plain text only — never rendered as HTML. */}
      <p className={open ? "whitespace-pre-line" : "line-clamp-2 whitespace-pre-line"}>{text}</p>
      {text.length > 140 && (
        <button className="mt-1 text-xs font-medium text-brand-700 hover:underline" onClick={() => setOpen(!open)}>
          {open ? "Show less" : "Read manifesto"}
        </button>
      )}
    </div>
  );
}

/** Read-only ballot: positions and their candidates. */
export function BallotView({ positions, showMatric = false }: { positions: BallotPosition[]; showMatric?: boolean }) {
  if (positions.length === 0) {
    return <p className="text-sm text-neutral-600">No positions yet.</p>;
  }
  return (
    <div className="space-y-6">
      {positions.map((position) => (
        <section key={position.id}>
          <h3 className="text-base font-semibold text-neutral-900">{position.title}</h3>
          {position.description && <p className="text-sm text-neutral-600">{position.description}</p>}
          {position.max_selections > 1 && (
            <p className="text-xs text-neutral-600">{position.max_selections} seats</p>
          )}
          {position.candidates.length === 1 && position.max_selections === 1 && (
            <p className="text-xs text-neutral-600">Unopposed: voters choose Yes or No.</p>
          )}
          <ul className="mt-3 grid gap-3 sm:grid-cols-2">
            {position.candidates.map((candidate) => (
              <li key={candidate.id} className="rounded-2xl bg-white p-4 shadow-card">
                <div className="flex items-center gap-3">
                  <Avatar name={candidate.full_name} photoUrl={candidate.photo_url} />
                  <div className="min-w-0">
                    <p className="font-medium text-neutral-900">
                      {candidate.full_name}
                      {candidate.ballot_name && (
                        <span className="text-neutral-600"> “{candidate.ballot_name}”</span>
                      )}
                    </p>
                    <p className="text-xs text-neutral-600">
                      {[candidate.level && `${candidate.level} level`, showMatric && candidate.matric]
                        .filter(Boolean)
                        .join(" · ")}
                    </p>
                  </div>
                </div>
                {candidate.manifesto && <Manifesto text={candidate.manifesto} />}
              </li>
            ))}
          </ul>
        </section>
      ))}
    </div>
  );
}
