"use client";

import type { components } from "@/lib/api-schema";
import { formatDateTime } from "@/lib/format";

import { Alert, Badge, Button } from "./ui";

type ResultOut = components["schemas"]["ResultOut"];
type ResultPosition = ResultOut["positions"][number];

function percent(part: number, whole: number): string {
  return whole > 0 ? `${Math.round((1000 * part) / whole) / 10}%` : "0%";
}

/**
 * One ranked bar per candidate (single series, one hue: no legend needed).
 * Bars grow from a common baseline; the value sits beside the bar in text
 * colour; "Elected"/"Tie" are text badges, so nothing relies on colour alone.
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
    <section className="break-inside-avoid rounded-xl bg-white p-4 ring-1 ring-neutral-300/70 sm:p-5">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h3 className="text-base font-semibold text-neutral-900">{position.title}</h3>
        <p className="text-sm text-neutral-600">
          {valid} {valid === 1 ? "vote" : "votes"}
          {position.abstentions > 0 && ` · ${position.abstentions} abstained`}
          {position.seats > 1 && ` · ${position.seats} seats`}
        </p>
      </div>
      {position.unopposed && !position.tie && !position.candidates[0]?.is_winner && (
        <p className="mt-2 text-sm text-neutral-700">Not elected: more voters answered No than Yes for the only candidate.</p>
      )}
      {position.tie && (
        <p className="mt-2 text-sm text-amber-800">
          <span aria-hidden>⚠ </span>Tie: no winner is declared for the tied seat. The ELCOM resolves it off-platform.
        </p>
      )}
      <ol className="mt-4 space-y-3">
        {rows.map((row) => (
          <li key={row.key} title={`${row.label}: ${row.votes} votes (${percent(row.votes, valid)})`}>
            <div className="flex items-baseline justify-between gap-3 text-sm">
              <span className={row.winner ? "font-semibold text-neutral-900" : "text-neutral-700"}>
                {row.label} {row.winner && <Badge tone="green">Elected</Badge>}
                {row.tie && <Badge tone="amber">Tie</Badge>}
              </span>
              <span className="shrink-0 tabular-nums text-neutral-600">
                {row.votes} <span className="text-neutral-500">({percent(row.votes, valid)})</span>
              </span>
            </div>
            <div className="mt-1 h-3 w-full">
              <div
                className="h-3 rounded-r-[4px] bg-brand-500 [print-color-adjust:exact]"
                style={{
                  width: `${(row.votes / max) * 100}%`,
                  minWidth: row.votes > 0 ? 4 : 0,
                }}
              />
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
        <p className="text-xs tracking-wide text-neutral-600 uppercase">MAU VOTE · Modibbo Adama University</p>
        <h1 className="mt-1 text-2xl font-semibold text-neutral-900">{result.election_title} — results</h1>
        {official ? (
          <p className="mt-1 text-sm text-neutral-700">Official results, published {formatDateTime(result.published_at!)}.</p>
        ) : (
          <p className="mt-1 text-sm font-semibold text-red-700">
            UNOFFICIAL — {result.status === "VERIFIED" ? "verified but not yet published" : "not yet verified"}. Not for announcement.
          </p>
        )}
      </header>
      <dl className="grid grid-cols-3 gap-2 sm:grid-cols-4 sm:gap-3">
        <div className="rounded-xl bg-white p-3 ring-1 ring-neutral-300/70 sm:p-4">
          <dt className="text-xs text-neutral-600 sm:text-sm">Ballots cast</dt>
          <dd className="text-xl font-semibold tabular-nums sm:text-2xl">{result.total_ballots}</dd>
        </div>
        {result.eligible !== null && (
          <div className="rounded-xl bg-white p-3 ring-1 ring-neutral-300/70 sm:p-4">
            <dt className="text-xs text-neutral-600 sm:text-sm">Eligible voters</dt>
            <dd className="text-xl font-semibold tabular-nums sm:text-2xl">{result.eligible}</dd>
          </div>
        )}
        {result.turnout_percent !== null && (
          <div className="rounded-xl bg-white p-3 ring-1 ring-neutral-300/70 sm:p-4">
            <dt className="text-xs text-neutral-600 sm:text-sm">Turnout</dt>
            <dd className="text-xl font-semibold tabular-nums sm:text-2xl">{result.turnout_percent}%</dd>
          </div>
        )}
      </dl>
      {result.verification_note && (
        <Alert tone="info" title="Note from the ELCOM">
          {result.verification_note}
        </Alert>
      )}
      {result.positions.map((p) => (
        <PositionResult key={p.id} position={p} />
      ))}
      <details className="rounded-xl bg-white p-4 text-sm ring-1 ring-neutral-300/70 print:hidden">
        <summary className="cursor-pointer font-medium text-neutral-900">Integrity fingerprints</summary>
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
      Print / Save as PDF
    </Button>
  );
}

export type { ResultOut };
