"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";

import { StatusBadge, VotingWindow } from "@/components/elections";
import { Icon } from "@/components/icons";
import { Alert, Button, Card, EmptyState, Field, Input, Loading, PageHeader } from "@/components/ui";
import { api, errorMessage, type ElectionDetail, type ElectionSummary, type Page } from "@/lib/api";

export default function ElcomElectionsPage() {
  const [creating, setCreating] = useState(false);
  const elections = useQuery({
    queryKey: ["elcom", "elections"],
    queryFn: () => api<Page<ElectionSummary>>("/elcom/elections"),
  });

  return (
    <>
      <PageHeader
        title="Elections"
        description="Create an election, set up its ballot, then schedule it"
        actions={!creating && <Button onClick={() => setCreating(true)}><Icon name="plus" className="size-4" />New election</Button>}
      />
      {creating && <CreateElection onClose={() => setCreating(false)} />}
      <Card>
        {elections.isPending ? (
          <Loading />
        ) : elections.isError ? (
          <Alert tone="error">{errorMessage(elections.error)}</Alert>
        ) : elections.data.items.length === 0 ? (
          <EmptyState title="No elections yet" text="Start with New election: add positions and candidates, then set the dates." />
        ) : (
          <ul className="-my-2 divide-y divide-neutral-950/[0.06]">
            {elections.data.items.map((e) => (
              <li key={e.id} className="flex flex-wrap items-center justify-between gap-3 py-3.5">
                <div className="min-w-0">
                  <Link href={`/elcom/elections/${e.id}`} className="font-medium text-neutral-950 hover:text-brand-700">
                    {e.title}
                  </Link>
                  <p className="mt-0.5 text-[0.8125rem] tabular-nums text-neutral-500">
                    {e.year} · {e.positions_count} positions · {e.candidates_count} candidates ·{" "}
                    <VotingWindow opensAt={e.opens_at} closesAt={e.closes_at} />
                  </p>
                </div>
                <StatusBadge status={e.status} />
              </li>
            ))}
          </ul>
        )}
      </Card>
    </>
  );
}

function CreateElection({ onClose }: { onClose: () => void }) {
  const router = useRouter();
  const queryClient = useQueryClient();
  const [title, setTitle] = useState("");
  const [year, setYear] = useState(String(new Date().getFullYear()));

  const create = useMutation({
    mutationFn: () =>
      api<ElectionDetail>("/elcom/elections", { method: "POST", body: { title, year: Number(year) } }),
    onSuccess: (election) => {
      queryClient.invalidateQueries({ queryKey: ["elcom"] });
      router.push(`/elcom/elections/${election.id}/ballot`);
    },
  });

  function submit(event: FormEvent) {
    event.preventDefault();
    create.mutate();
  }

  return (
    <Card className="mb-6" title="New election">
      <form onSubmit={submit} className="grid gap-4 sm:grid-cols-[1fr_8rem_auto] sm:items-end" noValidate>
        {create.isError && (
          <div className="sm:col-span-3">
            <Alert tone="error">{errorMessage(create.error)}</Alert>
          </div>
        )}
        <Field label="Title" htmlFor="election-title">
          <Input
            id="election-title"
            placeholder="NAITS General Election 2026"
            value={title}
            onChange={(e) => setTitle(e.target.value)}
          />
        </Field>
        <Field label="Year" htmlFor="election-year">
          <Input
            id="election-year"
            type="number"
            min={2000}
            max={2100}
            value={year}
            onChange={(e) => setYear(e.target.value)}
          />
        </Field>
        <div className="flex gap-2">
          <Button type="submit" loading={create.isPending} disabled={title.trim().length < 3}>
            Create
          </Button>
          <Button type="button" variant="secondary" onClick={onClose}>
            Cancel
          </Button>
        </div>
      </form>
    </Card>
  );
}
