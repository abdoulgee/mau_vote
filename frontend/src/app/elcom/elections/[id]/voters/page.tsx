"use client";

import { useQuery } from "@tanstack/react-query";
import { useParams } from "next/navigation";

import { Alert, Card, Loading } from "@/components/ui";
import { VotersTable } from "@/components/voters-table";
import { api, type RegistryStatsOut } from "@/lib/api";
import { useElection } from "@/lib/elections";

export default function ElcomVotersPage() {
  const { id } = useParams<{ id: string }>();
  const election = useElection("elcom", id);
  if (!election.data) return <Loading />;
  return (
    <div className="space-y-4">
      {election.data.voting_mode === "OPEN" && (
        <Alert tone="info">
          This election uses open voting: students are recorded here when they vote, not before.
        </Alert>
      )}
      <LevelStats electionId={id} />
      <VotersTable area="elcom" electionId={id} canReview />
    </div>
  );
}

function percent(part: number, whole: number): string {
  return whole > 0 ? `${Math.round((1000 * part) / whole) / 10}%` : "—";
}

/** Registrations and turnout per level, to spot a level that is under-registered. */
function LevelStats({ electionId }: { electionId: string }) {
  const stats = useQuery({
    queryKey: ["elcom", "registry-stats", electionId],
    queryFn: () => api<RegistryStatsOut>(`/elcom/elections/${electionId}/reports/registry-stats`),
  });
  const levels = stats.data?.levels ?? [];
  // A single "no level" row says nothing the summary does not already say.
  if (levels.length === 0 || (levels.length === 1 && levels[0].level === null)) return null;
  return (
    <Card title="By level">
      <div className="-mx-4 overflow-x-auto sm:-mx-5">
        <table className="stack-table min-w-full text-left text-sm">
          <thead className="border-b border-neutral-950/[0.07] bg-neutral-50 text-[0.8125rem] text-neutral-600">
            <tr>
              <th className="px-5 py-2 font-medium">Level</th>
              <th className="px-3 py-2 text-right font-medium">Registered</th>
              <th className="px-3 py-2 text-right font-medium">Eligible</th>
              <th className="px-3 py-2 text-right font-medium">Rejected</th>
              <th className="px-3 py-2 text-right font-medium">Voted</th>
              <th className="px-5 py-2 text-right font-medium">Turnout</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-neutral-950/[0.06]">
            {levels.map((row) => (
              <tr key={row.level ?? "none"}>
                <td data-primary className="px-5 py-2.5">{row.level ? `${row.level} level` : "Level not given"}</td>
                <td data-label="Registered" className="px-3 py-2.5 text-right tabular-nums">{row.registered}</td>
                <td data-label="Eligible" className="px-3 py-2.5 text-right tabular-nums">{row.eligible}</td>
                <td data-label="Rejected" className="px-3 py-2.5 text-right tabular-nums">{row.rejected}</td>
                <td data-label="Voted" className="px-3 py-2.5 text-right tabular-nums">{row.voted}</td>
                <td data-label="Turnout" className="px-5 py-2.5 text-right tabular-nums">{percent(row.voted, row.eligible)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Card>
  );
}
