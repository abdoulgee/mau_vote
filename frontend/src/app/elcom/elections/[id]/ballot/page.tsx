"use client";

import { useMutation, useQuery } from "@tanstack/react-query";
import { useParams } from "next/navigation";
import { useState, type FormEvent } from "react";

import { Avatar, BallotView } from "@/components/elections";
import { Alert, Button, Card, Field, Input, Loading, Select } from "@/components/ui";
import {
  api,
  errorMessage,
  type ElectionDetail,
  type ElectionSummary,
  type Page,
  type PositionOut,
} from "@/lib/api";
import { useElection, useRefreshElection } from "@/lib/elections";

import { CandidateEditor } from "./candidate-editor";

export default function BallotPage() {
  const { id } = useParams<{ id: string }>();
  const election = useElection("elcom", id);
  if (!election.data) return <Loading />;
  const e = election.data;

  if (e.status !== "DRAFT") {
    return (
      <div className="space-y-4">
        <Alert tone="info">
          The ballot is locked because this election is no longer a draft.
          {e.allowed_actions.includes("unschedule") && " Unschedule it from the Overview tab to make changes."}
        </Alert>
        <Card>
          <BallotView positions={e.positions} showMatric />
        </Card>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <AddPosition election={e} />
      {e.positions.length === 0 && <CopyPositions election={e} />}
      {e.positions.map((position, index) => (
        <PositionCard
          key={position.id}
          election={e}
          position={position}
          isFirst={index === 0}
          isLast={index === e.positions.length - 1}
        />
      ))}
    </div>
  );
}

function AddPosition({ election }: { election: ElectionDetail }) {
  const refresh = useRefreshElection("elcom", election.id);
  const [title, setTitle] = useState("");
  const [seats, setSeats] = useState("1");
  const add = useMutation({
    mutationFn: () =>
      api<PositionOut>(`/elcom/elections/${election.id}/positions`, {
        method: "POST",
        body: { title, max_selections: Number(seats) },
      }),
    onSuccess: () => {
      setTitle("");
      setSeats("1");
      refresh();
    },
  });

  function submit(event: FormEvent) {
    event.preventDefault();
    add.mutate();
  }

  return (
    <Card title="Add a position" description="e.g. President, General Secretary, PRO. Voters see positions in this order.">
      <form onSubmit={submit} className="grid gap-3 sm:grid-cols-[1fr_7rem_auto] sm:items-end" noValidate>
        {add.isError && (
          <div className="sm:col-span-3">
            <Alert tone="error">{errorMessage(add.error)}</Alert>
          </div>
        )}
        <Field label="Position title" htmlFor="position-title">
          <Input id="position-title" value={title} onChange={(e) => setTitle(e.target.value)} />
        </Field>
        <Field label="Seats" htmlFor="position-seats">
          <Input
            id="position-seats"
            type="number"
            min={1}
            max={20}
            value={seats}
            onChange={(e) => setSeats(e.target.value)}
          />
        </Field>
        <Button type="submit" loading={add.isPending} disabled={title.trim().length < 2}>
          Add position
        </Button>
      </form>
    </Card>
  );
}

function CopyPositions({ election }: { election: ElectionDetail }) {
  const refresh = useRefreshElection("elcom", election.id);
  const [source, setSource] = useState("");
  const others = useQuery({
    queryKey: ["elcom", "elections"],
    queryFn: () => api<Page<ElectionSummary>>("/elcom/elections"),
  });
  const copy = useMutation({
    mutationFn: () =>
      api<PositionOut[]>(`/elcom/elections/${election.id}/positions/copy-from/${source}`, { method: "POST" }),
    onSuccess: () => refresh(),
  });
  const candidates = others.data?.items.filter((e) => e.id !== election.id && e.positions_count > 0) ?? [];
  if (candidates.length === 0) return null;

  return (
    <Card title="Reuse positions" description="Copy the positions (not the candidates) from a previous election.">
      <div className="flex flex-wrap gap-2">
        <Select aria-label="Election to copy from" value={source} onChange={(e) => setSource(e.target.value)}>
          <option value="">Choose an election…</option>
          {candidates.map((e) => (
            <option key={e.id} value={e.id}>
              {e.title} ({e.positions_count} positions)
            </option>
          ))}
        </Select>
        <Button variant="secondary" disabled={!source} loading={copy.isPending} onClick={() => copy.mutate()}>
          Copy positions
        </Button>
      </div>
      {copy.isError && <Alert tone="error">{errorMessage(copy.error)}</Alert>}
    </Card>
  );
}

function PositionCard({
  election,
  position,
  isFirst,
  isLast,
}: {
  election: ElectionDetail;
  position: PositionOut;
  isFirst: boolean;
  isLast: boolean;
}) {
  const refresh = useRefreshElection("elcom", election.id);
  const base = `/elcom/elections/${election.id}/positions`;
  const [editing, setEditing] = useState(false);
  const [adding, setAdding] = useState(false);
  const [editingCandidate, setEditingCandidate] = useState<string | null>(null);

  const mutate = useMutation({
    mutationFn: (request: { path: string; method: "PATCH" | "DELETE" | "POST"; body?: unknown }) =>
      api<unknown>(request.path, { method: request.method, body: request.body }),
    onSuccess: () => {
      setEditing(false);
      refresh();
    },
  });

  function move(offset: number) {
    const ids = election.positions.map((p) => p.id);
    const from = ids.indexOf(position.id);
    ids.splice(from, 1);
    ids.splice(from + offset, 0, position.id);
    mutate.mutate({ path: `${base}/reorder`, method: "POST", body: { ordered_ids: ids } });
  }

  const unopposed = position.candidates.length === 1 && position.max_selections === 1;

  return (
    <Card
      title={position.title}
      description={[
        position.max_selections > 1 ? `${position.max_selections} seats` : "1 seat",
        position.allow_abstain ? "voters may abstain" : "a choice is required",
        unopposed && "unopposed: Yes/No vote",
      ]
        .filter(Boolean)
        .join(" · ")}
      actions={
        <>
          <Button variant="ghost" aria-label="Move up" disabled={isFirst} onClick={() => move(-1)}>
            ↑
          </Button>
          <Button variant="ghost" aria-label="Move down" disabled={isLast} onClick={() => move(1)}>
            ↓
          </Button>
          <Button variant="secondary" onClick={() => setEditing(!editing)}>
            Edit
          </Button>
          <Button
            variant="ghost"
            onClick={() => mutate.mutate({ path: `${base}/${position.id}`, method: "DELETE" })}
          >
            Remove
          </Button>
        </>
      }
    >
      {mutate.isError && <Alert tone="error">{errorMessage(mutate.error)}</Alert>}
      {editing && (
        <EditPosition
          position={position}
          saving={mutate.isPending}
          onSave={(body) => mutate.mutate({ path: `${base}/${position.id}`, method: "PATCH", body })}
          onCancel={() => setEditing(false)}
        />
      )}

      <ul className="divide-y divide-neutral-100">
        {position.candidates.map((candidate) =>
          editingCandidate === candidate.id ? (
            <li key={candidate.id} className="py-3">
              <CandidateEditor
                election={election}
                positionId={position.id}
                candidate={candidate}
                onDone={() => setEditingCandidate(null)}
              />
            </li>
          ) : (
            <li key={candidate.id} className="flex items-center justify-between gap-3 py-3">
              <div className="flex min-w-0 items-center gap-3">
                <Avatar name={candidate.full_name} photoUrl={candidate.photo_url} size={44} />
                <div className="min-w-0">
                  <p className="font-medium text-neutral-900">
                    {candidate.full_name}
                    {candidate.ballot_name && <span className="text-neutral-600"> “{candidate.ballot_name}”</span>}
                  </p>
                  <p className="text-xs text-neutral-600">
                    {[candidate.matric, candidate.level && `${candidate.level} level`, !candidate.photo_url && "no photo"]
                      .filter(Boolean)
                      .join(" · ")}
                  </p>
                </div>
              </div>
              <Button variant="secondary" onClick={() => setEditingCandidate(candidate.id)}>
                Edit
              </Button>
            </li>
          ),
        )}
      </ul>
      {position.candidates.length === 0 && !adding && (
        <p className="py-2 text-sm text-neutral-600">No candidates yet.</p>
      )}
      <div className="pt-3">
        {adding ? (
          <CandidateEditor election={election} positionId={position.id} onDone={() => setAdding(false)} />
        ) : (
          <Button variant="secondary" onClick={() => setAdding(true)}>
            Add candidate
          </Button>
        )}
      </div>
    </Card>
  );
}

function EditPosition({
  position,
  saving,
  onSave,
  onCancel,
}: {
  position: PositionOut;
  saving: boolean;
  onSave: (body: object) => void;
  onCancel: () => void;
}) {
  const [title, setTitle] = useState(position.title);
  const [seats, setSeats] = useState(String(position.max_selections));
  const [abstain, setAbstain] = useState(position.allow_abstain);
  return (
    <form
      className="mb-4 grid gap-3 rounded-md bg-neutral-50 p-4 sm:grid-cols-[1fr_7rem]"
      onSubmit={(event) => {
        event.preventDefault();
        onSave({ title, max_selections: Number(seats), allow_abstain: abstain });
      }}
    >
      <Field label="Title" htmlFor={`title-${position.id}`}>
        <Input id={`title-${position.id}`} value={title} onChange={(e) => setTitle(e.target.value)} />
      </Field>
      <Field label="Seats" htmlFor={`seats-${position.id}`}>
        <Input
          id={`seats-${position.id}`}
          type="number"
          min={1}
          max={20}
          value={seats}
          onChange={(e) => setSeats(e.target.value)}
        />
      </Field>
      <label className="flex items-center gap-2 text-sm text-neutral-700 sm:col-span-2">
        <input
          type="checkbox"
          className="size-4 accent-brand-700"
          checked={abstain}
          onChange={(e) => setAbstain(e.target.checked)}
        />
        Voters may abstain (skip) this position
      </label>
      <div className="flex gap-2 sm:col-span-2">
        <Button type="submit" loading={saving}>
          Save
        </Button>
        <Button type="button" variant="secondary" onClick={onCancel}>
          Cancel
        </Button>
      </div>
    </form>
  );
}
