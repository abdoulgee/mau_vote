"use client";

import { useQuery } from "@tanstack/react-query";

import { api, type ElectionStatus, type TurnoutOut } from "@/lib/api";
import { formatDateTime } from "@/lib/format";

import { Icon } from "./icons";
import { Card, Loading } from "./ui";

const REASON_LABELS: Record<string, string> = {
  BAD_CODE: "Wrong matric number or code",
  ALREADY_VOTED: "Tried to vote twice",
  WRONG_DEPARTMENT: "Matric from another department",
  BAD_MATRIC_FORMAT: "Invalid matric number",
  NOT_ELIGIBLE: "Not approved / revoked",
  INVALID_BALLOT: "Incomplete or invalid ballot",
  SESSION_EXPIRED: "Session expired",
  NOT_OPEN: "Outside voting hours",
};

/** Live turnout. Counts only: per-candidate results stay hidden until voting closes. */
export function TurnoutCard({ area, electionId, status }: { area: "elcom" | "admin"; electionId: string; status: ElectionStatus }) {
  const turnout = useQuery({
    queryKey: [area, "turnout", electionId],
    queryFn: () => api<TurnoutOut>(`/${area}/elections/${electionId}/turnout`),
    refetchInterval: status === "OPEN" ? 15_000 : false,
  });
  if (!turnout.data) return <Card title="Turnout"><Loading /></Card>;
  const t = turnout.data;
  const rejections = Object.entries(t.rejections).sort((a, b) => b[1] - a[1]);

  const live = status === "OPEN";
  return (
    <Card
      title="Turnout"
      description={live ? "Updates every 15 seconds. Results stay hidden until voting closes" : undefined}
      actions={
        area === "elcom" && (
          <a
            href={`/api/v1/elcom/elections/${electionId}/reports/turnout`}
            className="inline-flex min-h-8 items-center gap-1.5 text-sm font-medium text-brand-600 hover:text-brand-800"
          >
            <Icon name="download" className="size-4" />
            CSV
          </a>
        )
      }
    >
      <div className="flex flex-wrap items-end justify-between gap-x-6 gap-y-3">
        <p className="text-neutral-600">
          <span className="font-display text-[2.75rem] leading-none font-semibold tracking-[-0.03em] tabular-nums text-neutral-950">{t.voted}</span>
          {t.eligible !== null ? (
            <span className="ml-2 tabular-nums">of {t.eligible} eligible voters have voted</span>
          ) : (
            <span className="ml-2">{t.voted === 1 ? "vote" : "votes"} cast</span>
          )}
        </p>
        {t.turnout_percent !== null && (
          <p className="rounded-full bg-volt px-3 py-1.5 font-display text-lg leading-none font-semibold tabular-nums text-ink">{t.turnout_percent}%</p>
        )}
      </div>
      {t.turnout_percent !== null && (
        <div
          className="mt-4 h-3 overflow-hidden rounded-full bg-neutral-950/[0.07]"
          role="meter"
          aria-valuemin={0}
          aria-valuemax={100}
          aria-valuenow={t.turnout_percent}
          aria-label="Turnout"
        >
          <div
            className="h-full rounded-full bg-brand-500 transition-[width] duration-500"
            style={{ width: `${Math.min(t.turnout_percent, 100)}%`, minWidth: t.voted > 0 ? 8 : 0 }}
          />
        </div>
      )}
      {live && (
        <p className="mt-3 flex items-center gap-2 text-xs text-neutral-500">
          <span aria-hidden className="size-1.5 rounded-full bg-emerald-600" />
          Live · last updated {formatTime(turnout.dataUpdatedAt)}
        </p>
      )}
      {t.voting_mode === "OPEN" && (
        <p className="mt-3 text-[0.8125rem] text-neutral-600">Open voting has no fixed list of voters, so turnout cannot be shown as a percentage.</p>
      )}

      {rejections.length > 0 && (
        <div className="mt-6">
          <h3 className="text-sm font-medium text-neutral-950">Refused attempts</h3>
          <ul className="mt-2 divide-y divide-neutral-950/[0.06] text-sm text-neutral-700">
            {rejections.map(([reason, count]) => (
              <li key={reason} className="flex justify-between gap-4 py-2">
                <span>{REASON_LABELS[reason] ?? reason}</span>
                <span className="tabular-nums text-neutral-950">{count}</span>
              </li>
            ))}
          </ul>
        </div>
      )}

      {t.timeline.length > 0 && (
        <details className="mt-5 text-sm">
          <summary className="flex min-h-8 cursor-pointer items-center font-medium text-neutral-950">Turnout over time</summary>
          <table className="mt-2 w-full text-left">
            <tbody className="divide-y divide-neutral-950/[0.06]">
              {t.timeline.map((point) => (
                <tr key={point.taken_at}>
                  <td className="py-2 text-neutral-600">{formatDateTime(point.taken_at)}</td>
                  <td className="py-2 text-right tabular-nums">{point.voted}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </details>
      )}
    </Card>
  );
}

const clock = new Intl.DateTimeFormat("en-NG", { timeZone: "Africa/Lagos", timeStyle: "short" });
function formatTime(ms: number): string {
  return clock.format(new Date(ms));
}
