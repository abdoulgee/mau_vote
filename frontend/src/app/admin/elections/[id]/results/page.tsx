"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useParams } from "next/navigation";

import { PrintButton, ResultsView } from "@/components/results-view";
import { Alert, Loading, PageHeader } from "@/components/ui";
import { api, errorMessage, type ResultOut } from "@/lib/api";
import { useElection } from "@/lib/elections";

export default function AdminResultsPage() {
  const { id } = useParams<{ id: string }>();
  const election = useElection("admin", id);
  const result = useQuery({
    queryKey: ["admin", "results", id],
    queryFn: () => api<ResultOut>(`/admin/elections/${id}/results`),
    retry: false,
  });
  return (
    <>
      <div className="print:hidden">
        <Link href={`/admin/elections/${id}`} className="text-sm text-emerald-700 hover:underline">
          ← {election.data?.title ?? "Election"}
        </Link>
        <PageHeader
          title="Results"
          description="Read-only. Verification and publication are done by the department's ELCOM."
          actions={
            result.data && (
              <div className="flex gap-2">
                <PrintButton />
                <a
                  href={`/api/v1/admin/elections/${id}/results/export`}
                  className="inline-flex rounded-md bg-white px-3.5 py-2 text-sm font-medium text-slate-800 ring-1 ring-inset ring-slate-300 hover:bg-slate-50"
                >
                  Download CSV
                </a>
              </div>
            )
          }
        />
      </div>
      {result.isPending ? (
        <Loading />
      ) : result.isError ? (
        <Alert tone="info">{errorMessage(result.error)}</Alert>
      ) : (
        <ResultsView result={result.data} />
      )}
    </>
  );
}
