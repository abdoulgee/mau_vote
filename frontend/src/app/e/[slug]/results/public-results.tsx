"use client";

import { useQuery } from "@tanstack/react-query";
import { useParams } from "next/navigation";

import { PrintButton, ResultsView } from "@/components/results-view";
import { Alert, BackLink, Loading } from "@/components/ui";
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
        <BackLink href={`/e/${slug}`}>Election page</BackLink>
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
          <div className="mt-6 mb-6 print:hidden">
            <p className="text-sm font-medium text-neutral-600">{result.data.election_title}</p>
            <h1 className="mt-2 font-display text-[2.25rem] leading-[1.05] font-semibold tracking-[-0.035em] text-neutral-950 sm:text-[2.75rem]">Official results</h1>
          </div>
          <ResultsView result={result.data} />
        </>
      )}
    </>
  );
}
