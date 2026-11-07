"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";

import { Alert, Button, Card, Field, Input, Loading, PageHeader } from "@/components/ui";
import { api, ApiError, errorMessage, type SettingsOut, type SettingsUpdate } from "@/lib/api";

export default function SettingsPage() {
  const settings = useQuery({ queryKey: ["admin", "settings"], queryFn: () => api<SettingsOut>("/admin/settings") });
  return (
    <>
      <PageHeader title="Settings" description="Platform-wide rules. Every change is recorded in the audit log." />
      {settings.isPending ? (
        <Loading />
      ) : settings.isError ? (
        <Alert tone="error">{errorMessage(settings.error)}</Alert>
      ) : (
        <div className="max-w-3xl space-y-6">
          <MatricFormat settings={settings.data} />
          <Retention settings={settings.data} />
        </div>
      )}
    </>
  );
}

function useSave() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (body: SettingsUpdate) => api<SettingsOut>("/admin/settings", { method: "PATCH", body }),
    onSuccess: (updated) => queryClient.setQueryData(["admin", "settings"], updated),
  });
}

function SaveError({ error }: { error: Error | null }) {
  if (!error) return null;
  const elections = error instanceof ApiError ? (error.details.elections as string[] | undefined) : undefined;
  return (
    <Alert tone="error">
      {errorMessage(error)}
      {elections && elections.length > 0 && (
        <ul className="mt-2 list-disc pl-5">
          {elections.map((title) => (
            <li key={title}>{title}</li>
          ))}
        </ul>
      )}
    </Alert>
  );
}

function MatricFormat({ settings }: { settings: SettingsOut }) {
  const save = useSave();
  const [pattern, setPattern] = useState(settings.default_matric_pattern);

  function submit(event: FormEvent) {
    event.preventDefault();
    save.mutate({ default_matric_pattern: pattern });
  }

  return (
    <Card
      title="Default matric number format"
      description="Used by every department that has not set its own format. It decides which matric numbers can register, stand as candidates and vote."
    >
      <form onSubmit={submit} className="space-y-4" noValidate>
        <SaveError error={save.error} />
        {save.isSuccess && !save.isPending && <Alert tone="success">Saved.</Alert>}
        <Field
          label="Pattern (regular expression)"
          htmlFor="matric-pattern"
          hint={
            <>
              Must start with <code className="font-mono">^</code>, end with <code className="font-mono">$</code> and capture the
              department code as <code className="font-mono">(?P&lt;dept&gt;…)</code>. The built-in format accepts IFT/23U/2032 and
              AGR/23U/21U/4174.
            </>
          }
        >
          <Input
            id="matric-pattern"
            className="font-mono text-xs"
            spellCheck={false}
            autoCapitalize="none"
            value={pattern}
            onChange={(e) => setPattern(e.target.value)}
          />
        </Field>
        <p className="text-sm text-neutral-600">
          {settings.default_matric_pattern_is_builtin ? "Currently the built-in format." : "Currently a custom format."} It cannot be
          changed while a scheduled or open election depends on it.
        </p>
        <div className="flex flex-wrap gap-2">
          <Button type="submit" loading={save.isPending} disabled={!pattern.trim() || pattern === settings.default_matric_pattern}>
            Save format
          </Button>
          {!settings.default_matric_pattern_is_builtin && (
            <Button
              type="button"
              variant="secondary"
              disabled={save.isPending}
              onClick={() =>
                save.mutate(
                  { default_matric_pattern: "" },
                  { onSuccess: (updated) => setPattern(updated.default_matric_pattern) },
                )
              }
            >
              Restore built-in format
            </Button>
          )}
        </div>
      </form>
    </Card>
  );
}

function Retention({ settings }: { settings: SettingsOut }) {
  const save = useSave();
  const [pii, setPii] = useState(String(settings.pii_retention_days));
  const [identity, setIdentity] = useState(String(settings.identity_retention_days));
  const unchanged = Number(pii) === settings.pii_retention_days && Number(identity) === settings.identity_retention_days;

  function submit(event: FormEvent) {
    event.preventDefault();
    save.mutate({ pii_retention_days: Number(pii), identity_retention_days: Number(identity) });
  }

  return (
    <Card
      title="Data retention"
      description="Counted from when an election's results are published (or it is cancelled). Counts, results and the audit log are always kept."
    >
      <form onSubmit={submit} className="space-y-4" noValidate>
        <SaveError error={save.error} />
        {save.isSuccess && !save.isPending && <Alert tone="success">Saved.</Alert>}
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="Delete contact details after (days)" htmlFor="pii-days" hint="Phone numbers, emails and other form answers. 30–3650.">
            <Input id="pii-days" type="number" inputMode="numeric" min={30} max={3650} value={pii} onChange={(e) => setPii(e.target.value)} />
          </Field>
          <Field
            label="Anonymise names and matric numbers after (days)"
            htmlFor="identity-days"
            hint="At least as long as contact details. 30–3650."
          >
            <Input
              id="identity-days"
              type="number"
              inputMode="numeric"
              min={30}
              max={3650}
              value={identity}
              onChange={(e) => setIdentity(e.target.value)}
            />
          </Field>
        </div>
        <Button type="submit" loading={save.isPending} disabled={unchanged || !pii || !identity}>
          Save retention
        </Button>
      </form>
    </Card>
  );
}
