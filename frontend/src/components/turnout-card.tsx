"use client";

import { useQuery } from "@tanstack/react-query";

import { api, type ElectionStatus, type TurnoutOut } from "@/lib/api";
import { formatDateTime } from "@/lib/format";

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

  return (
    <Card
      title="Turnout"
      description={status === "OPEN" ? "Updates every 15 seconds. Results stay hidden until voting closes." : undefined}
      actions={
        area === "elcom" && (
          <a
            href={`/api/v1/elcom/elections/${electionId}/reports/turnout`}
            className="text-sm font-medium text-brand-700 hover:underline"
          >
            Download CSV
          </a>
        )
      }
    >
      <div className="flex flex-wrap items-end gap-6">
        <div>
          <p className="text-sm text-neutral-600">Votes cast</p>
          <p className="text-3xl font-semibold tabular-nums">{t.voted}</p>
        </div>
        {t.eligible !== null && (
          <div>
            <p className="text-sm text-neutral-600">Eligible voters</p>
            <p className="text-3xl font-semibold tabular-nums">{t.eligible}</p>
          </div>
        )}
        {t.turnout_percent !== null && (
          <div>
            <p className="text-sm text-neutral-600">Turnout</p>
            <p className="text-3xl font-semibold tabular-nums">{t.turnout_percent}%</p>
          </div>
        )}
      </div>
      {t.turnout_percent !== null && (
        <div
          className="mt-4 h-2 overflow-hidden rounded-full bg-neutral-200"
          role="meter"
          aria-valuemin={0}
          aria-valuemax={100}
          aria-valuenow={t.turnout_percent}
          aria-label="Turnout"
        >
          <div className="h-full rounded-r-full bg-brand-500" style={{ width: `${Math.min(t.turnout_percent, 100)}%` }} />
        </div>
      )}
      {t.voting_mode === "OPEN" && (
        <p className="mt-3 text-xs text-neutral-600">Open voting has no fixed list of voters, so turnout cannot be shown as a percentage.</p>
      )}

      {rejections.length > 0 && (
        <div className="mt-5">
          <h3 className="text-sm font-medium text-neutral-900">Refused attempts</h3>
          <ul className="mt-2 space-y-1 text-sm text-neutral-700">
            {rejections.map(([reason, count]) => (
              <li key={reason} className="flex justify-between">
                <span>{REASON_LABELS[reason] ?? reason}</span>
                <span className="tabular-nums">{count}</span>
              </li>
            ))}
          </ul>
        </div>
      )}

      {t.timeline.length > 0 && (
        <details className="mt-5 text-sm">
          <summary className="cursor-pointer font-medium text-neutral-900">Turnout over time</summary>
          <table className="mt-2 w-full text-left">
            <tbody className="divide-y divide-neutral-100">
              {t.timeline.map((point) => (
                <tr key={point.taken_at}>
                  <td className="py-1 text-neutral-600">{formatDateTime(point.taken_at)}</td>
                  <td className="py-1 text-right tabular-nums">{point.voted}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </details>
      )}
    </Card>
  );
}
