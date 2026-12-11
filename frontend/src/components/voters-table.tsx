"use client";

import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { api, errorMessage, type BulkReviewOut, type Page, type RegistrySummary, type VoterOut } from "@/lib/api";
import { formatDateTime } from "@/lib/format";

import { ConfirmDialog } from "./confirm-dialog";
import { Alert, Badge, Button, Card, EmptyState, Field, Input, Loading, Pagination, Select, Textarea } from "./ui";

const PAGE_SIZE = 50;

type Filter = { status: string; voted: string; disputed: string };
type Action = "approve" | "reject" | "dispute" | "reissue" | "reveal" | "bulk-approve" | "bulk-reject" | "export";

const STATUS_TONE = { PENDING: "amber", ELIGIBLE: "green", REJECTED: "red" } as const;

/**
 * The voter registry for one election. `canReview` is true for the ELCOM;
 * the System Admin gets the same list read-only (plus audited reveal/export).
 */
export function VotersTable({ area, electionId, canReview }: { area: "elcom" | "admin"; electionId: string; canReview: boolean }) {
  const queryClient = useQueryClient();
  const base = `/${area}/elections/${electionId}`;
  const [q, setQ] = useState("");
  const [filter, setFilter] = useState<Filter>({ status: "", voted: "", disputed: "" });
  const [page, setPage] = useState(1);
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [pending, setPending] = useState<{ action: Action; voter?: VoterOut } | null>(null);
  const [reason, setReason] = useState("");
  const [result, setResult] = useState<{ title: string; body: React.ReactNode } | null>(null);
  const [includeSensitive, setIncludeSensitive] = useState(false);

  const summary = useQuery({
    queryKey: [area, "voters-summary", electionId],
    queryFn: () => api<RegistrySummary>(`${base}/voters/summary`),
  });
  const voters = useQuery({
    queryKey: [area, "voters", electionId, { q, filter, page }],
    queryFn: () =>
      api<Page<VoterOut>>(`${base}/voters`, {
        query: { q, page, page_size: PAGE_SIZE, ...filter },
      }),
    placeholderData: keepPreviousData,
  });

  const refresh = () => queryClient.invalidateQueries({ queryKey: [area] });

  const act = useMutation({
    mutationFn: async ({ action, voter }: { action: Action; voter?: VoterOut }) => {
      const one = voter ? `${base}/voters/${voter.id}` : "";
      switch (action) {
        case "approve":
          return api<VoterOut>(`${one}/approve`, { method: "POST" });
        case "reject":
        case "dispute":
          return api<VoterOut>(`${one}/${action}`, { method: "POST", body: { reason } });
        case "reissue":
          return api<{ voting_code: string }>(`${one}/reissue-code`, { method: "POST" });
        case "reveal":
          return api<{ answers: Record<string, unknown> }>(`${one}/reveal`, { method: "POST" });
        case "bulk-approve":
        case "bulk-reject":
          return api<BulkReviewOut>(`${base}/voters/bulk`, {
            method: "POST",
            body: {
              action: action === "bulk-approve" ? "approve" : "reject",
              ids: [...selected],
              reason: action === "bulk-reject" ? reason : null,
            },
          });
        case "export":
          downloadFile(`/api/v1${base}/voters/export${includeSensitive ? "?include_sensitive=true" : ""}`);
          return null;
      }
    },
    onSuccess: (data, { action, voter }) => {
      setPending(null);
      refresh();
      if (action === "reissue" && data && "voting_code" in data) {
        setResult({
          title: `New voting code for ${voter?.full_name}`,
          body: (
            <>
              <p>Give this code to the student in person. It is shown only once; their old code no longer works.</p>
              <p className="mt-3 rounded-md bg-neutral-100 p-3 text-center font-mono text-2xl tracking-widest">{data.voting_code}</p>
            </>
          ),
        });
      } else if (action === "reveal" && data && "answers" in data) {
        setResult({
          title: `Contact details for ${voter?.full_name}`,
          body: (
            <dl className="grid grid-cols-[8rem_1fr] gap-2 text-sm">
              {Object.entries(data.answers).map(([key, value]) => (
                <div key={key} className="contents">
                  <dt className="text-neutral-600">{key}</dt>
                  <dd>{Array.isArray(value) ? value.join(", ") : String(value)}</dd>
                </div>
              ))}
            </dl>
          ),
        });
      } else if (action.startsWith("bulk") && data && "updated" in data) {
        setSelected(new Set());
        setResult({
          title: "Bulk review finished",
          body: (
            <p>
              {data.updated} updated{data.skipped.length > 0 && `, ${data.skipped.length} skipped (${data.skipped[0].reason})`}.
            </p>
          ),
        });
      }
    },
  });

  function start(action: Action, voter?: VoterOut) {
    act.reset();
    setReason("");
    if (action === "approve") {
      act.mutate({ action, voter });
      return;
    }
    setPending({ action, voter });
  }

  const s = summary.data;
  const chip = (label: string, value: number | undefined, next: Partial<Filter>) => {
    const active = Object.entries(next).every(([k, v]) => filter[k as keyof Filter] === v);
    return (
      <button
        key={label}
        onClick={() => {
          setFilter(active ? { status: "", voted: "", disputed: "" } : { status: "", voted: "", disputed: "", ...next });
          setPage(1);
        }}
        className={`rounded-3xl px-3.5 py-2.5 text-left ${active ? "bg-brand-50 ring-2 ring-brand-500" : "bg-surface shadow-card hover:ring-1 hover:ring-neutral-300"}`}
      >
        <span className="block text-xs text-neutral-600">{label}</span>
        <span className="block text-xl font-medium tabular-nums">{value ?? "—"}</span>
      </button>
    );
  };

  const needsReason = pending && ["reject", "dispute", "bulk-reject"].includes(pending.action);
  const dialogText: Record<string, { title: string; confirm: string; body: string; tone: "primary" | "danger" }> = {
    reject: { title: "Reject this registration?", confirm: "Reject", tone: "danger", body: "The student cannot vote unless they register again. If they already voted, mark the record as disputed instead." },
    dispute: { title: "Mark as disputed?", confirm: "Mark disputed", tone: "primary", body: "Use this for a voter who has already voted when their eligibility is later questioned. Their ballot cannot be identified or removed." },
    reissue: { title: "Issue a new voting code?", confirm: "Issue code", tone: "danger", body: "Only do this after verifying the student in person. The old code stops working. This is recorded in the audit log." },
    reveal: { title: "Reveal contact details?", confirm: "Reveal", tone: "primary", body: "Phone numbers and emails are hidden by default. Revealing them is recorded in the audit log." },
    "bulk-approve": { title: `Approve ${selected.size} registrations?`, confirm: "Approve", tone: "primary", body: "Each pending registration becomes eligible to vote. Others are skipped." },
    "bulk-reject": { title: `Reject ${selected.size} registrations?`, confirm: "Reject", tone: "danger", body: "Registrations of students who already voted are skipped." },
    export: { title: "Export the voter registry?", confirm: "Download CSV", tone: "primary", body: "Exports are recorded in the audit log. Keep the file secure and delete it when no longer needed." },
  };

  return (
    <div className="space-y-4">
      <div className="grid grid-cols-2 gap-2 sm:grid-cols-4 lg:grid-cols-7">
        {chip("Registered", s?.total, {})}
        {chip("Pending", s?.pending, { status: "PENDING" })}
        {chip("Eligible", s?.eligible, { status: "ELIGIBLE" })}
        {chip("Rejected", s?.rejected, { status: "REJECTED" })}
        {chip("Disputed", s?.disputed, { disputed: "true" })}
        {chip("Voted", s?.voted, { voted: "true" })}
        {chip("Not voted", s?.not_voted, { voted: "false" })}
      </div>

      <Card>
        <div className="mb-4 flex flex-wrap items-center gap-3">
          <Input
            className="max-w-xs"
            type="search"
            placeholder="Search matric or name"
            aria-label="Search voters"
            value={q}
            onChange={(e) => {
              setQ(e.target.value);
              setPage(1);
            }}
          />
          <Select
            aria-label="Filter by status"
            value={filter.status}
            onChange={(e) => {
              setFilter({ ...filter, status: e.target.value });
              setPage(1);
            }}
          >
            <option value="">Any status</option>
            <option value="PENDING">Pending</option>
            <option value="ELIGIBLE">Eligible</option>
            <option value="REJECTED">Rejected</option>
          </Select>
          <div className="ml-auto flex flex-wrap gap-2">
            {canReview && selected.size > 0 && (
              <>
                <Button variant="secondary" onClick={() => start("bulk-approve")}>
                  Approve {selected.size}
                </Button>
                <Button variant="secondary" onClick={() => start("bulk-reject")}>
                  Reject {selected.size}
                </Button>
              </>
            )}
            <Button variant="secondary" onClick={() => start("export")}>
              Export CSV
            </Button>
          </div>
        </div>

        {act.isError && !pending && <Alert tone="error">{errorMessage(act.error)}</Alert>}
        {voters.isPending ? (
          <Loading />
        ) : voters.isError ? (
          <Alert tone="error">{errorMessage(voters.error)}</Alert>
        ) : voters.data.items.length === 0 ? (
          <EmptyState title="No registrations match" text="Try another search or status, or share the registration link with students." />
        ) : (
          <>
            <div className="-mx-4 overflow-x-auto sm:-mx-5">
              <table className="stack-table min-w-full text-left text-sm">
                <thead className="border-b border-neutral-950/[0.07] bg-neutral-50 text-[0.8125rem] text-neutral-600">
                  <tr>
                    {canReview && (
                      <th className="px-5 py-2">
                        <input
                          type="checkbox"
                          aria-label="Select all on this page"
                          className="size-5 accent-neutral-950 sm:size-4"
                          checked={voters.data.items.every((v) => selected.has(v.id))}
                          onChange={(e) =>
                            setSelected(e.target.checked ? new Set(voters.data.items.map((v) => v.id)) : new Set())
                          }
                        />
                      </th>
                    )}
                    <th className="px-3 py-2 font-medium">Matric</th>
                    <th className="px-3 py-2 font-medium">Name</th>
                    <th className="px-3 py-2 font-medium">Level</th>
                    <th className="px-3 py-2 font-medium">Status</th>
                    <th className="px-3 py-2 font-medium">Registered</th>
                    <th className="px-3 py-2 font-medium" />
                  </tr>
                </thead>
                <tbody className="divide-y divide-neutral-950/[0.06]">
                  {voters.data.items.map((v) => (
                    <tr key={v.id} className="align-middle">
                      {canReview && (
                        <td data-label="Select" className="px-5 py-2.5">
                          <input
                            type="checkbox"
                            aria-label={`Select ${v.full_name}`}
                            className="size-5 accent-neutral-950 sm:size-4"
                            checked={selected.has(v.id)}
                            onChange={(e) => {
                              const next = new Set(selected);
                              if (e.target.checked) next.add(v.id);
                              else next.delete(v.id);
                              setSelected(next);
                            }}
                          />
                        </td>
                      )}
                      <td data-label="Matric" className="whitespace-nowrap px-3 py-2.5 font-mono text-xs">{v.matric}</td>
                      <td data-primary className="px-3 py-2.5">
                        {v.full_name}
                        {v.rejection_reason && <span className="block text-xs text-red-700">{v.rejection_reason}</span>}
                        {v.disputed && <span className="block text-xs text-amber-700">Disputed: {v.dispute_reason}</span>}
                      </td>
                      <td data-label="Level" className="px-3 py-2.5">{v.level ?? "—"}</td>
                      <td data-label="Status" className="whitespace-nowrap px-3 py-2.5">
                        <span className="inline-flex flex-wrap justify-end gap-1">
                          <Badge tone={STATUS_TONE[v.status]}>{v.status.toLowerCase()}</Badge>
                          {v.voted && <Badge tone="blue">voted</Badge>}
                        </span>
                      </td>
                      <td data-label="Registered" className="whitespace-nowrap px-3 py-2.5 text-neutral-600">{formatDateTime(v.created_at)}</td>
                      <td data-actions className="whitespace-nowrap px-3 py-2.5 text-right">
                        <div className="flex justify-end gap-1">
                          {canReview && v.status === "PENDING" && (
                            <Button variant="secondary" onClick={() => start("approve", v)} loading={act.isPending && act.variables?.voter?.id === v.id}>
                              Approve
                            </Button>
                          )}
                          {canReview && v.status !== "REJECTED" && !v.voted && (
                            <Button variant="ghost" onClick={() => start("reject", v)}>Reject</Button>
                          )}
                          {canReview && !v.disputed && v.status !== "REJECTED" && (
                            <Button variant="ghost" onClick={() => start("dispute", v)}>Dispute</Button>
                          )}
                          {canReview && v.source === "REGISTRY_FORM" && v.status !== "REJECTED" && !v.voted && (
                            <Button variant="ghost" onClick={() => start("reissue", v)}>New code</Button>
                          )}
                          {Object.keys(v.answers).length > 0 && (
                            <Button variant="ghost" onClick={() => start("reveal", v)}>Details</Button>
                          )}
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <Pagination page={page} pageSize={PAGE_SIZE} total={voters.data.total} onPage={setPage} />
          </>
        )}
      </Card>

      {pending && (
        <ConfirmDialog
          open
          title={dialogText[pending.action].title}
          confirmLabel={dialogText[pending.action].confirm}
          tone={dialogText[pending.action].tone}
          loading={act.isPending}
          error={act.isError ? errorMessage(act.error) : null}
          onConfirm={() => (!needsReason || reason.trim().length >= 5) && act.mutate(pending)}
          onClose={() => setPending(null)}
        >
          {pending.voter && (
            <p className="font-medium">
              {pending.voter.full_name} · <span className="font-mono">{pending.voter.matric}</span>
            </p>
          )}
          <p>{dialogText[pending.action].body}</p>
          {needsReason && (
            <Field label="Reason (recorded in the audit log)" htmlFor="voter-reason" hint="At least 5 characters.">
              <Textarea id="voter-reason" rows={2} value={reason} onChange={(e) => setReason(e.target.value)} />
            </Field>
          )}
          {pending.action === "export" && (
            <label className="flex items-center gap-2">
              <input type="checkbox" className="size-5 accent-neutral-950 sm:size-4" checked={includeSensitive} onChange={(e) => setIncludeSensitive(e.target.checked)} />
              Include phone numbers and emails
            </label>
          )}
        </ConfirmDialog>
      )}
      {result && (
        <ConfirmDialog open title={result.title} confirmLabel="Done" onConfirm={() => setResult(null)} onClose={() => setResult(null)}>
          {result.body}
        </ConfirmDialog>
      )}
    </div>
  );
}

/** Same-origin GET download (the session cookie is sent; the server audits it). */
function downloadFile(url: string) {
  const link = document.createElement("a");
  link.href = url;
  link.download = "";
  document.body.appendChild(link);
  link.click();
  link.remove();
}
