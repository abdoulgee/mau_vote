"use client";

import { useMutation } from "@tanstack/react-query";
import { useParams } from "next/navigation";
import { useState, type FormEvent } from "react";

import { Icon } from "@/components/icons";
import { Alert, Button, Card, Field, Input, Loading, Textarea } from "@/components/ui";
import { api, ApiError, errorMessage, type ElectionDetail, type ElectionUpdate, type VotingMode } from "@/lib/api";
import { useElection, useRefreshElection } from "@/lib/elections";

// Codes accepted besides the department's own code (e.g. a renamed department's old code).
const MAX_EXTRA_CODES = 3;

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
  const own = election.department_code;
  const [extraCodes, setExtraCodes] = useState<string[]>(election.accepted_codes.filter((c) => c !== own));
  const [pattern, setPattern] = useState(election.matric_pattern ?? "");

  const changes: ElectionUpdate = {};
  if (title !== election.title) changes.title = title;
  if (Number(year) !== election.year) changes.year = Number(year);
  if (description !== (election.description ?? "")) changes.description = description || null;
  if (mode !== election.voting_mode) changes.voting_mode = mode;
  const codeList = [own, ...extraCodes.map((c) => c.trim().toUpperCase()).filter(Boolean)];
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

        <Card title="Matric numbers" description="Voters' and candidates' matric numbers must start with one of these codes.">
          <div className="grid gap-4">
            <MatricCodes own={own} extra={extraCodes} onChange={setExtraCodes} />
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
        <div className="sticky bottom-[calc(6.5rem+env(safe-area-inset-bottom))] -mx-4 flex items-center gap-3 border-t border-neutral-950/[0.07] bg-neutral-100/95 px-4 py-3 backdrop-blur-md sm:mx-0 sm:px-0 md:bottom-0">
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
        selected ? "bg-brand-50/50 ring-2 ring-brand-500" : "bg-surface ring-neutral-950/[0.1] hover:ring-neutral-950/20"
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

function MatricCodes({ own, extra, onChange }: { own: string; extra: string[]; onChange: (codes: string[]) => void }) {
  const [draft, setDraft] = useState("");
  const code = draft.trim().toUpperCase();
  const valid = /^[A-Z]{2,10}$/.test(code);
  const duplicate = code === own || extra.includes(code);
  const full = extra.length >= MAX_EXTRA_CODES;

  function add() {
    if (!valid || duplicate || full) return;
    onChange([...extra, code]);
    setDraft("");
  }

  return (
    <div>
      <p className="text-sm font-medium text-neutral-900">Accepted matric codes</p>
      <p className="mt-0.5 text-[0.8125rem] text-neutral-600">
        {own} is always accepted. Optionally add up to {MAX_EXTRA_CODES} more, e.g. an old code if the department was renamed.
      </p>
      <ul className="mt-3 flex flex-wrap gap-2" aria-label="Accepted codes">
        <li className="inline-flex h-9 items-center gap-1.5 rounded-full bg-neutral-900 px-3.5 font-mono text-sm text-white">
          {own}
          <span className="font-sans text-xs text-white/60">department</span>
        </li>
        {extra.map((c) => (
          <li key={c} className="inline-flex h-9 items-center gap-1 rounded-full bg-neutral-100 pr-1 pl-3.5 font-mono text-sm text-neutral-900 ring-1 ring-neutral-950/[0.08]">
            {c}
            <button
              type="button"
              onClick={() => onChange(extra.filter((x) => x !== c))}
              className="grid size-7 place-items-center rounded-full text-neutral-500 hover:bg-neutral-950/[0.06] hover:text-neutral-900"
              aria-label={`Remove ${c}`}
            >
              <Icon name="x" className="size-3.5" />
            </button>
          </li>
        ))}
      </ul>
      {!full ? (
        <div className="mt-3 flex max-w-sm gap-2">
          <Input
            aria-label="New matric code"
            placeholder="e.g. INT"
            maxLength={10}
            className="font-mono uppercase"
            value={draft}
            onChange={(e) => setDraft(e.target.value.replace(/[^A-Za-z]/g, ""))}
            onKeyDown={(e) => {
              if (e.key === "Enter") {
                e.preventDefault();
                add();
              }
            }}
          />
          <Button type="button" variant="secondary" onClick={add} disabled={!valid || duplicate}>
            Add code
          </Button>
        </div>
      ) : (
        <p className="mt-3 text-[0.8125rem] text-neutral-600">You have added the maximum of {MAX_EXTRA_CODES} extra codes.</p>
      )}
      {duplicate && code && <p className="mt-1.5 text-[0.8125rem] text-red-700">{code} is already in the list.</p>}
    </div>
  );
}
