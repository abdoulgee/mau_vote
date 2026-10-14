"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";

import { StatusBadge } from "@/components/elections";
import { Alert, Badge, Card, Loading, PageHeader } from "@/components/ui";
import { api, errorMessage, type OversightRow, type ParticipationRow } from "@/lib/api";
import { formatDateTime } from "@/lib/format";

export default function ReportsPage() {
  return (
    <>
      <PageHeader title="Reports" description="Across every department. Department histories are on each department's page." />
      <div className="space-y-6">
        <RegistryOversight />
        <Participation />
      </div>
    </>
  );
}

function RegistryOversight() {
  const report = useQuery({
    queryKey: ["admin", "reports", "registry-oversight"],
    queryFn: () => api<OversightRow[]>("/admin/reports/registry-oversight"),
  });
  return (
    <>
      <Card
        title="Registry oversight"
        description="The platform cannot check the university's student records, so watch for signs of fake registrations or code abuse."
      >
        {report.isPending ? (
          <Loading />
        ) : report.isError ? (
          <Alert tone="error">{errorMessage(report.error)}</Alert>
        ) : report.data.length === 0 ? (
          <p className="text-sm text-slate-500">No elections yet.</p>
        ) : (
          <div className="-mx-5 overflow-x-auto">
            <table className="min-w-full text-left text-sm">
              <thead className="text-xs uppercase tracking-wide text-slate-500">
                <tr>
                  <th className="px-5 py-2 font-medium">Election</th>
                  <th className="px-3 py-2 text-right font-medium">Registered</th>
                  <th className="px-3 py-2 text-right font-medium">Eligible</th>
                  <th className="px-3 py-2 text-right font-medium">Rejected</th>
                  <th className="px-3 py-2 text-right font-medium">Disputed</th>
                  <th className="px-3 py-2 text-right font-medium">Codes reissued</th>
                  <th className="px-3 py-2 text-right font-medium">Votes</th>
                  <th className="px-3 py-2 text-right font-medium">Failed codes</th>
                  <th className="px-5 py-2 font-medium">Attention</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {report.data.map((r) => (
                  <tr key={r.election_id} className="align-top">
                    <td className="px-5 py-3">
                      <Link href={`/admin/elections/${r.election_id}`} className="font-medium text-emerald-800 hover:underline">
                        {r.department_code} — {r.title}
                      </Link>
                      <div className="mt-1">
                        <StatusBadge status={r.status} />
                      </div>
                    </td>
                    {[r.registered, r.eligible, r.rejected, r.disputed, r.codes_reissued, r.votes, r.failed_code_attempts].map((n, i) => (
                      <td key={i} className="px-3 py-3 text-right tabular-nums">
                        {n}
                      </td>
                    ))}
                    <td className="px-5 py-3">
                      {r.flags.length === 0 ? (
                        <span className="text-slate-400">—</span>
                      ) : (
                        <ul className="space-y-1">
                          {r.flags.map((f) => (
                            <li key={f}>
                              <Badge tone="amber">{f}</Badge>
                            </li>
                          ))}
                        </ul>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </>
  );
}

function Participation() {
  const report = useQuery({
    queryKey: ["admin", "reports", "participation"],
    queryFn: () => api<ParticipationRow[]>("/admin/reports/participation"),
  });
  return (
    <Card title="Participation" description="Turnout of every counted election, taken from its stored result.">
      {report.isPending ? (
        <Loading />
      ) : report.isError ? (
        <Alert tone="error">{errorMessage(report.error)}</Alert>
      ) : report.data.length === 0 ? (
        <p className="text-sm text-slate-500">No election has been counted yet.</p>
      ) : (
        <>
          <div className="-mx-5 overflow-x-auto">
            <table className="min-w-full text-left text-sm">
              <thead className="text-xs uppercase tracking-wide text-slate-500">
                <tr>
                  <th className="px-5 py-2 font-medium">Election</th>
                  <th className="px-3 py-2 font-medium">Closed</th>
                  <th className="px-3 py-2 text-right font-medium">Eligible</th>
                  <th className="px-3 py-2 text-right font-medium">Voted</th>
                  <th className="px-5 py-2 text-right font-medium">Turnout</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {report.data.map((r) => (
                  <tr key={r.election_id}>
                    <td className="px-5 py-3">
                      <Link href={`/admin/elections/${r.election_id}`} className="font-medium text-emerald-800 hover:underline">
                        {r.department_code} — {r.title}
                      </Link>
                      <span className="ml-2 text-xs text-slate-500">{r.voting_mode === "OPEN" ? "Open mode" : "Registry"}</span>
                    </td>
                    <td className="px-3 py-3 text-slate-600">{r.closed_at ? formatDateTime(r.closed_at) : "—"}</td>
                    <td className="px-3 py-3 text-right tabular-nums">{r.eligible ?? "—"}</td>
                    <td className="px-3 py-3 text-right tabular-nums">{r.voted}</td>
                    <td className="px-5 py-3 text-right tabular-nums">{r.turnout_percent === null ? "—" : `${r.turnout_percent}%`}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <a
            href="/api/v1/admin/reports/participation/export"
            className="mt-4 inline-flex rounded-md bg-white px-3.5 py-2 text-sm font-medium text-slate-800 ring-1 ring-inset ring-slate-300 hover:bg-slate-50"
          >
            Download CSV
          </a>
        </>
      )}
    </Card>
  );
}
