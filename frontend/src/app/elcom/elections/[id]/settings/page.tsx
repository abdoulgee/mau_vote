"use client";

import { useMutation } from "@tanstack/react-query";
import { useParams } from "next/navigation";
import { useState, type FormEvent } from "react";

import { Alert, Button, Card, Field, Input, Loading, Textarea } from "@/components/ui";
import { api, ApiError, errorMessage, type ElectionDetail, type ElectionUpdate, type VotingMode } from "@/lib/api";
import { useElection, useRefreshElection } from "@/lib/elections";
import { fromLagosInput, toLagosInput } from "@/lib/format";

export default function SettingsPage() {
  const { id } = useParams<{ id: string }>();
  const election = useElection("elcom", id);
  if (!election.data) return <Loading />;
  // Remount the form whenever the server version changes so it shows fresh values.
  return <SettingsForm key={election.data.version} election={election.data} />;
}

function SettingsForm({ election }: { election: ElectionDetail }) {
  const refresh = useRefreshElection("elcom", election.id);
  const locked = election.status !== "DRAFT";

  const [title, setTitle] = useState(election.title);
  const [year, setYear] = useState(String(election.year));
  const [description, setDescription] = useState(election.description ?? "");
  const [mode, setMode] = useState<VotingMode | null>(election.voting_mode);
  const [opensAt, setOpensAt] = useState(toLagosInput(election.opens_at));
  const [closesAt, setClosesAt] = useState(toLagosInput(election.closes_at));
  const [codes, setCodes] = useState(election.accepted_codes.join(", "));
  const [pattern, setPattern] = useState(election.matric_pattern ?? "");

  const changes: ElectionUpdate = {};
  if (title !== election.title) changes.title = title;
  if (Number(year) !== election.year) changes.year = Number(year);
  if (description !== (election.description ?? "")) changes.description = description || null;
  if (mode !== election.voting_mode) changes.voting_mode = mode;
  if (opensAt !== toLagosInput(election.opens_at)) changes.opens_at = fromLagosInput(opensAt);
  if (closesAt !== toLagosInput(election.closes_at)) changes.closes_at = fromLagosInput(closesAt);
  const codeList = codes
    .split(/[\s,]+/)
    .map((c) => c.trim().toUpperCase())
    .filter(Boolean);
  if (codeList.join(",") !== election.accepted_codes.join(",")) changes.accepted_codes = codeList;
  if (pattern !== (election.matric_pattern ?? "")) changes.matric_pattern = pattern || null;
  const dirty = Object.keys(changes).length > 0;

  const save = useMutation({
    mutationFn: () =>
      api<ElectionDetail>(`/elcom/elections/${election.id}`, {
        method: "PATCH",
        body: changes,
        ifMatch: election.version,
      }),
    onSuccess: (updated) => refresh(updated),
    onError: (error) => {
      // Someone else (same shared account, another device) saved first.
      if (error instanceof ApiError && error.code === "VERSION_CONFLICT") refresh();
    },
  });

  const acknowledge = useMutation({
    mutationFn: () =>
      api<ElectionDetail>(`/elcom/elections/${election.id}/acknowledge-open-mode`, { method: "POST" }),
    onSuccess: (updated) => refresh(updated),
  });

  function submit(event: FormEvent) {
    event.preventDefault();
    save.mutate();
  }

  return (
    <form onSubmit={submit} className="space-y-6" noValidate>
      {locked && (
        <Alert tone="info">Settings are locked because this election is no longer a draft.</Alert>
      )}
      {save.isError && <Alert tone="error">{errorMessage(save.error)}</Alert>}

      <fieldset disabled={locked} className="space-y-6">
        <Card title="Details">
          <div className="grid gap-4 sm:grid-cols-[1fr_8rem]">
            <Field label="Title" htmlFor="s-title">
              <Input id="s-title" value={title} onChange={(e) => setTitle(e.target.value)} />
            </Field>
            <Field label="Year" htmlFor="s-year">
              <Input id="s-year" type="number" value={year} onChange={(e) => setYear(e.target.value)} />
            </Field>
            <div className="sm:col-span-2">
              <Field label="Description (optional)" htmlFor="s-description" hint="Shown on the public election page.">
                <Textarea
                  id="s-description"
                  rows={3}
                  value={description}
                  onChange={(e) => setDescription(e.target.value)}
                />
              </Field>
            </div>
          </div>
        </Card>

        <Card title="Voting mode">
          <div className="grid gap-3 md:grid-cols-2">
            <ModeOption
              value="REGISTRY"
              current={mode}
              onSelect={setMode}
              title="Registry"
              text="Students register first through a form you configure. Only eligible registered voters can vote, using the voting code they receive."
            />
            <ModeOption
              value="OPEN"
              current={mode}
              onSelect={setMode}
              title="Open"
              text="No registration. Any student can vote by entering a matric number with your department code."
            />
          </div>
          {mode === "OPEN" && (
            <div className="mt-4">
              <Alert tone="warning" title="Understand the limits of open voting">
                <p>
                  Open mode only checks that a matric number starts with your department code. It does{" "}
                  <strong>not</strong> verify that the student exists or is enrolled. Anyone who knows or guesses a
                  valid-looking matric number can vote with it, and the real student will then be blocked. Use
                  Registry mode if this risk is not acceptable.
                </p>
                {election.voting_mode === "OPEN" &&
                  (election.open_mode_ack_at ? (
                    <p className="mt-2 font-medium">Acknowledged.</p>
                  ) : (
                    <Button
                      type="button"
                      className="mt-3"
                      variant="secondary"
                      loading={acknowledge.isPending}
                      onClick={() => acknowledge.mutate()}
                    >
                      I understand these limits
                    </Button>
                  ))}
                {election.voting_mode !== "OPEN" && (
                  <p className="mt-2 text-xs">Save to switch modes, then acknowledge this warning.</p>
                )}
              </Alert>
            </div>
          )}
        </Card>

        <Card title="Voting window" description="Times are in West Africa Time (WAT). Voting opens and closes automatically.">
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label="Voting opens" htmlFor="s-opens">
              <Input id="s-opens" type="datetime-local" value={opensAt} onChange={(e) => setOpensAt(e.target.value)} />
            </Field>
            <Field label="Voting closes" htmlFor="s-closes">
              <Input
                id="s-closes"
                type="datetime-local"
                value={closesAt}
                onChange={(e) => setClosesAt(e.target.value)}
              />
            </Field>
          </div>
        </Card>

        <Card title="Matric numbers" description="Voters' and candidates' matric numbers must start with one of these codes.">
          <div className="grid gap-4">
            <Field
              label="Accepted department codes"
              htmlFor="s-codes"
              hint={`Must include ${election.department_code}. Add an old code only if the department was renamed.`}
            >
              <Input id="s-codes" value={codes} onChange={(e) => setCodes(e.target.value)} />
            </Field>
            <Field
              label="Custom matric format (advanced, optional)"
              htmlFor="s-pattern"
              hint={`Leave empty to use: ${election.effective_matric_pattern}`}
            >
              <Input
                id="s-pattern"
                className="font-mono text-xs"
                value={pattern}
                onChange={(e) => setPattern(e.target.value)}
              />
            </Field>
          </div>
        </Card>
      </fieldset>

      {!locked && (
        <div className="sticky bottom-0 flex items-center gap-3 border-t border-neutral-200 bg-neutral-50/95 py-3">
          <Button type="submit" loading={save.isPending} disabled={!dirty}>
            Save settings
          </Button>
          {dirty && <span className="text-sm text-neutral-600">You have unsaved changes.</span>}
        </div>
      )}
    </form>
  );
}

function ModeOption({
  value,
  current,
  onSelect,
  title,
  text,
}: {
  value: VotingMode;
  current: VotingMode | null;
  onSelect: (mode: VotingMode) => void;
  title: string;
  text: string;
}) {
  const selected = current === value;
  return (
    <label
      className={`flex cursor-pointer gap-3 rounded-lg p-4 ring-1 ${
        selected ? "bg-brand-100 ring-2 ring-neutral-950" : "bg-white ring-neutral-300"
      }`}
    >
      <input
        type="radio"
        name="voting-mode"
        className="mt-1 accent-brand-700"
        checked={selected}
        onChange={() => onSelect(value)}
      />
      <span>
        <span className="block font-medium text-neutral-900">{title}</span>
        <span className="block text-sm text-neutral-600">{text}</span>
      </span>
    </label>
  );
}
