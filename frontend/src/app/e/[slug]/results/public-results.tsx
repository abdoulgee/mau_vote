"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useParams } from "next/navigation";

import { PrintButton, ResultsView } from "@/components/results-view";
import { Alert, Loading } from "@/components/ui";
import { api, type ResultOut } from "@/lib/api";

export function PublicResults() {
  const { slug } = useParams<{ slug: string }>();
  const result = useQuery({
    queryKey: ["public", "results", slug],
    queryFn: () => api<ResultOut>(`/public/elections/${slug}/results`),
    retry: false,
  });
  return (
    <>
      <div className="flex items-center justify-between gap-3 print:hidden">
        <Link href={`/e/${slug}`} className="text-sm text-emerald-700 hover:underline">
          ← Election page
        </Link>
        {result.data && <PrintButton />}
      </div>
      {result.isPending ? (
        <Loading />
      ) : result.isError ? (
        <div className="mt-6">
          <Alert tone="info" title="Results are not published yet">
            Results appear here once the ELCOM has verified and published them.
          </Alert>
        </div>
      ) : (
        <>
          <h1 className="mt-4 mb-6 text-3xl font-semibold tracking-tight text-slate-900 print:hidden">{result.data.election_title} — results</h1>
          <ResultsView result={result.data} />
        </>
      )}
    </>
  );
}
