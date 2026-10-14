"use client";

import { useMutation, useQuery } from "@tanstack/react-query";
import { useParams } from "next/navigation";
import { useState } from "react";

import { ConfirmDialog } from "@/components/confirm-dialog";
import { PrintButton, ResultsView } from "@/components/results-view";
import { Alert, Button, Card, CopyField, Field, Loading, Textarea } from "@/components/ui";
import { api, ApiError, errorMessage, type ElectionDetail, type ResultOut } from "@/lib/api";
import { useElection, useRefreshElection } from "@/lib/elections";

export default function ElcomResultsPage() {
  const { id } = useParams<{ id: string }>();
  const election = useElection("elcom", id);
  const refreshElection = useRefreshElection("elcom", id);
  const [note, setNote] = useState("");
  const [confirmPublish, setConfirmPublish] = useState(false);

  const result = useQuery({
    queryKey: ["elcom", "results", id, election.data?.status],
    queryFn: () => api<ResultOut>(`/elcom/elections/${id}/results`),
    retry: false,
  });
  const verify = useMutation({
    mutationFn: () => api<ElectionDetail>(`/elcom/elections/${id}/results/verify`, { method: "POST", body: { note: note || null } }),
    onSuccess: (updated) => refreshElection(updated),
  });
  const publish = useMutation({
    mutationFn: () => api<ElectionDetail>(`/elcom/elections/${id}/results/publish`, { method: "POST" }),
    onSuccess: (updated) => {
      setConfirmPublish(false);
      refreshElection(updated);
    },
  });

  if (!election.data || result.isPending) return <Loading />;
  const e = election.data;

  if (result.isError) {
    const notYet = result.error instanceof ApiError && result.error.status === 404;
    return (
      <Alert tone={notYet ? "info" : "error"} title={notYet ? "No results yet" : "Could not load results"}>
        {notYet
          ? e.status === "CLOSED"
            ? "Voting has closed. The ballots are being sealed and counted; this takes a few seconds."
            : "Results appear here after voting closes. Nobody can see any count while voting is open."
          : errorMessage(result.error)}
      </Alert>
    );
  }
  const r = result.data;
  const publicLink = `${typeof window === "undefined" ? "" : window.location.origin}/e/${e.slug}/results`;

  return (
    <div className="grid gap-6 xl:grid-cols-[2fr_1fr]">
      <ResultsView result={r} />
      <div className="space-y-6 print:hidden">
        {r.status === "DRAFT" && (
          <Card title="1. Verify" description="The system re-counts every ballot and checks it reproduces these results exactly.">
            <div className="space-y-3">
              {verify.isError && <Alert tone="error">{errorMessage(verify.error)}</Alert>}
              <Field
                label="Note (optional, published with the results)"
                htmlFor="verify-note"
                hint="For example, how a tie was resolved."
              >
                <Textarea id="verify-note" rows={3} value={note} onChange={(ev) => setNote(ev.target.value)} />
              </Field>
              <Button onClick={() => verify.mutate()} loading={verify.isPending}>
                Verify results
              </Button>
            </div>
          </Card>
        )}
        {r.status === "VERIFIED" && (
          <Card title="2. Publish" description="Publishing makes the results public. Published results can never be changed.">
            {publish.isError && <Alert tone="error">{errorMessage(publish.error)}</Alert>}
            <Button onClick={() => setConfirmPublish(true)}>Publish results</Button>
          </Card>
        )}
        {r.status === "PUBLISHED" && (
          <Card title="Published" description="Share the results page with students.">
            <CopyField value={publicLink} label="Public results link" />
          </Card>
        )}
        {r.status !== "FAILED" && (
          <Card title="Export">
            <div className="flex flex-wrap gap-2">
              <PrintButton />
              <a
              href={`/api/v1/elcom/elections/${id}/results/export`}
              className="inline-flex rounded-md bg-white px-3.5 py-2 text-sm font-medium text-slate-800 ring-1 ring-inset ring-slate-300 hover:bg-slate-50"
            >
                Download CSV
              </a>
            </div>
          </Card>
        )}
      </div>
      {confirmPublish && (
        <ConfirmDialog
          open
          title="Publish the results?"
          confirmLabel="Publish"
          tone="danger"
          loading={publish.isPending}
          error={publish.isError ? errorMessage(publish.error) : null}
          onConfirm={() => publish.mutate()}
          onClose={() => setConfirmPublish(false)}
        >
          <p>
            Anyone will be able to see these results. Before publishing, the system checks that the ballots are exactly the ones that were
            verified. This cannot be undone.
          </p>
        </ConfirmDialog>
      )}
    </div>
  );
}
