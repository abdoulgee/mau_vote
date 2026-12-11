"use client";

import type { components } from "@/lib/api-schema";
import { formatDateTime } from "@/lib/format";

import { Icon, InkTick } from "./icons";
import { Alert, Badge, Button, Stat, StatGroup } from "./ui";

type ResultOut = components["schemas"]["ResultOut"];
type ResultPosition = ResultOut["positions"][number];

function percent(part: number, whole: number): string {
  return whole > 0 ? `${Math.round((1000 * part) / whole) / 10}%` : "0%";
}

/**
 * One ranked bar per candidate, from a common baseline. Only the winner's bar
 * is in ink; the rest are neutral, so the declaration reads at a glance.
 * "Elected" and "Tie" are also written out, so nothing relies on colour alone.
 */
function PositionResult({ position }: { position: ResultPosition }) {
  const valid = position.unopposed ? (position.yes ?? 0) + (position.no ?? 0) : position.candidates.reduce((sum, c) => sum + c.votes, 0);
  const rows = position.unopposed
    ? [
        {
          key: "yes",
          label: `Yes — ${position.candidates[0]?.name}`,
          votes: position.yes ?? 0,
          winner: position.candidates[0]?.is_winner,
          tie: position.tie,
        },
        {
          key: "no",
          label: "No",
          votes: position.no ?? 0,
          winner: false,
          tie: false,
        },
      ]
    : position.candidates.map((c) => ({
        key: c.id,
        label: c.ballot_name ? `${c.name} “${c.ballot_name}”` : c.name,
        votes: c.votes,
        winner: c.is_winner,
        tie: c.is_tie,
      }));
  const max = Math.max(1, ...rows.map((r) => r.votes));

  return (
    <section className="break-inside-avoid rounded-[28px] bg-surface p-5 shadow-card sm:p-6 print:shadow-none print:ring-1 print:ring-neutral-300">
      <header className="flex flex-wrap items-center justify-between gap-x-3 gap-y-2">
        <h3 className="font-display text-xl font-semibold tracking-[-0.02em] text-neutral-950">{position.title}</h3>
        <p className="rounded-full bg-neutral-950/[0.06] px-2.5 py-1 text-xs font-semibold tabular-nums text-neutral-700">
          {valid} {valid === 1 ? "vote" : "votes"}
          {position.abstentions > 0 && ` · ${position.abstentions} abstained`}
          {position.seats > 1 && ` · ${position.seats} seats`}
        </p>
      </header>
      {position.unopposed && !position.tie && !position.candidates[0]?.is_winner && (
        <p className="mt-4 text-sm text-neutral-700">Not elected: more voters answered No than Yes for the only candidate.</p>
      )}
      {position.tie && (
        <p className="mt-4 flex gap-2 rounded-2xl bg-amber-50 px-3 py-2.5 text-sm text-amber-900">
          <Icon name="alert" className="mt-px size-4 shrink-0 text-amber-600" />
          Tie: no winner is declared for the tied seat. The ELCOM resolves it off-platform.
        </p>
      )}
      <ol className="mt-5 space-y-4">
        {rows.map((row) => (
          <li key={row.key} title={`${row.label}: ${row.votes} votes (${percent(row.votes, valid)})`}>
            <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
              <span className={row.winner ? "font-semibold text-neutral-950" : "font-medium text-neutral-700"}>{row.label}</span>
              {row.winner && (
                <span className="inline-flex items-center gap-1 rounded-full bg-volt py-0.5 pr-2 pl-1 text-xs font-semibold text-ink [print-color-adjust:exact]">
                  <InkTick className="size-3.5" />
                  <span>Elected</span>
                </span>
              )}
              {row.tie && <Badge tone="amber">Tie</Badge>}
            </div>
            {/* Pill bar (PingPoll): the count sits inside the fill; the share at the end of the track. */}
            <div className="relative mt-2 flex h-11 items-center rounded-full bg-neutral-950/[0.06] [print-color-adjust:exact]">
              <div
                className={`flex h-full items-center justify-end rounded-full px-4 font-display text-sm font-semibold tabular-nums [print-color-adjust:exact] ${
                  row.winner ? "bg-volt text-ink" : "bg-brand-500 text-white"
                }`}
                style={{ width: `max(3.25rem, ${(row.votes / max) * 100}%)` }}
              >
                {row.votes}
              </div>
              <span className="ml-auto pr-4 pl-3 text-xs font-semibold tabular-nums text-neutral-500">{percent(row.votes, valid)}</span>
            </div>
          </li>
        ))}
      </ol>
    </section>
  );
}

export function ResultsView({ result }: { result: ResultOut }) {
  if (result.status === "FAILED") {
    return (
      <Alert tone="error" title="Results were not counted: integrity check failed">
        <ul className="list-disc pl-5">
          {result.problems.map((p) => (
            <li key={p}>{p}</li>
          ))}
        </ul>
        <p className="mt-2">Do not announce any result. The failure is recorded in the audit log; contact the System Administrator.</p>
      </Alert>
    );
  }
  const official = result.status === "PUBLISHED";
  return (
    <div className="space-y-4">
      {/* Paper copy: a self-describing report, so a printout or PDF stands on its own. */}
      <header className="hidden border-b border-neutral-300 pb-3 print:block">
        <p className="text-xs text-neutral-600">MAU VOTE · Modibbo Adama University Yola</p>
        <h1 className="mt-1 text-2xl font-medium text-neutral-950">{result.election_title} — results</h1>
        {official ? (
          <p className="mt-1 text-sm text-neutral-700">Official results, published {formatDateTime(result.published_at!)}.</p>
        ) : (
          <p className="mt-1 text-sm font-medium text-red-700">
            UNOFFICIAL — {result.status === "VERIFIED" ? "verified but not yet published" : "not yet verified"}. Not for announcement.
          </p>
        )}
      </header>
      <StatGroup>
        <Stat label="Ballots cast" value={result.total_ballots} tone="blue" />
        {result.eligible !== null && <Stat label="Eligible voters" value={result.eligible} />}
        {result.turnout_percent !== null && <Stat label="Turnout" value={`${result.turnout_percent}%`} tone="volt" className="col-span-2 sm:col-span-1" />}
      </StatGroup>
      {result.verification_note && (
        <Alert tone="info" title="Note from the ELCOM">
          {result.verification_note}
        </Alert>
      )}
      {result.positions.map((p) => (
        <PositionResult key={p.id} position={p} />
      ))}
      <details className="rounded-[28px] bg-surface px-5 py-4 text-sm shadow-card sm:px-6 print:hidden">
        <summary className="flex min-h-8 cursor-pointer items-center font-medium text-neutral-950">
          <Icon name="shield" className="mr-2 size-[18px] text-neutral-500" />
          Integrity fingerprints
        </summary>
        <p className="mt-2 text-neutral-600">
          These hashes identify exactly this set of ballots and this result. If anyone altered a ballot or a number after publication, the
          fingerprints would no longer match.
        </p>
        <dl className="mt-2 space-y-1 font-mono text-xs break-all text-neutral-700">
          <div>
            <dt className="inline text-neutral-600">Result hash: </dt>
            <dd className="inline">{result.result_hash}</dd>
          </div>
          <div>
            <dt className="inline text-neutral-600">Ballot digest: </dt>
            <dd className="inline">{result.ballot_digest}</dd>
          </div>
        </dl>
        <p className="mt-2 text-xs text-neutral-600">
          Counted {formatDateTime(result.computed_at)}
          {result.verified_at && ` · verified ${formatDateTime(result.verified_at)}`}
          {result.published_at && ` · published ${formatDateTime(result.published_at)}`}
        </p>
      </details>
      <footer className="hidden break-inside-avoid text-xs text-neutral-600 print:block">
        <p>
          Result hash: <span className="font-mono break-all">{result.result_hash}</span>
        </p>
        <p>
          Ballot digest: <span className="font-mono break-all">{result.ballot_digest}</span>
        </p>
        <p className="mt-1">
          Counted {formatDateTime(result.computed_at)}
          {result.verified_at && ` · verified ${formatDateTime(result.verified_at)}`}
          {result.published_at && ` · published ${formatDateTime(result.published_at)}`}. Compare the result hash with the one shown on the
          public results page to confirm this copy is genuine.
        </p>
      </footer>
    </div>
  );
}

/** Opens the browser's print dialog; "Save as PDF" there gives a PDF report. */
export function PrintButton() {
  return (
    <Button type="button" variant="secondary" onClick={() => window.print()}>
      <Icon name="print" className="size-4" />
      Print / Save as PDF
    </Button>
  );
}

export type { ResultOut };
