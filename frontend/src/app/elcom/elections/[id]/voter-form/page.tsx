"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useParams } from "next/navigation";
import { useState, type FormEvent } from "react";

import { Alert, Badge, Button, Card, CopyField, Field, Input, Loading, Select, Textarea } from "@/components/ui";
import { api, ApiError, errorMessage, type ElectionDetail, type FieldIn, type FieldType, type FormOut } from "@/lib/api";
import { useElection } from "@/lib/elections";
import { fromLagosInput, toLagosInput } from "@/lib/format";

const TYPE_LABELS: Record<FieldType, string> = {
  TEXT: "Short text",
  TEXTAREA: "Long text",
  NUMBER: "Number",
  PHONE: "Phone number",
  EMAIL: "Email",
  DROPDOWN: "Dropdown",
  RADIO: "Single choice",
  CHECKBOX: "Checkboxes",
};
const CHOICE: FieldType[] = ["DROPDOWN", "RADIO", "CHECKBOX"];
const RESERVED = ["matric", "full_name"];

type Draft = FieldIn & { system: boolean; uid: string; optionsText: string };

function toDraft(f: FormOut["fields"][number]): Draft {
  return {
    field_key: f.field_key,
    field_type: f.field_type,
    label: f.label,
    required: f.required,
    placeholder: f.placeholder,
    help_text: f.help_text,
    options: f.options as FieldIn["options"],
    validation: f.validation as FieldIn["validation"],
    is_sensitive: f.is_sensitive,
    system: f.system_role !== null,
    uid: f.field_key,
    optionsText: (f.options ?? []).map((o) => o.label).join("\n"),
  };
}

function slugify(label: string): string {
  const slug = label
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "_")
    .replace(/^_+|_+$/g, "")
    .slice(0, 39);
  return /^[a-z]/.test(slug) ? slug : `f_${slug}`.slice(0, 39);
}

export default function VoterFormPage() {
  const { id } = useParams<{ id: string }>();
  const election = useElection("elcom", id);
  const [saved, setSaved] = useState(false);
  const form = useQuery({
    queryKey: ["elcom", "voter-form", id],
    queryFn: () => api<FormOut>(`/elcom/elections/${id}/voter-form`),
  });
  if (!election.data || !form.data) return <Loading />;
  // Remount on fresh server data; the "saved" notice lives here so it survives that.
  return (
    <Builder
      key={form.dataUpdatedAt}
      election={election.data}
      form={form.data}
      saved={saved}
      onSaved={setSaved}
    />
  );
}

function Builder({
  election,
  form,
  saved,
  onSaved,
}: {
  election: ElectionDetail;
  form: FormOut;
  saved: boolean;
  onSaved: (saved: boolean) => void;
}) {
  const queryClient = useQueryClient();
  const [title, setTitle] = useState(form.title);
  const [description, setDescription] = useState(form.description ?? "");
  const [autoApprove, setAutoApprove] = useState(form.auto_approve);
  const [publicRegister, setPublicRegister] = useState(form.public_register);
  const [opensAt, setOpensAt] = useState(toLagosInput(form.opens_at));
  const [closesAt, setClosesAt] = useState(toLagosInput(form.closes_at));
  const [fields, setFields] = useState<Draft[]>(form.fields.map(toDraft));
  const [newType, setNewType] = useState<FieldType>("TEXT");

  const registry = election.voting_mode === "REGISTRY";
  const editable = election.status === "DRAFT" || (election.status === "SCHEDULED" && registry);
  const base = `/elcom/elections/${election.id}/voter-form`;
  const refresh = (updated?: FormOut) => {
    if (updated) queryClient.setQueryData(["elcom", "voter-form", election.id], updated);
    queryClient.invalidateQueries({ queryKey: ["elcom"] });
  };

  const save = useMutation({
    mutationFn: () =>
      api<FormOut>(base, {
        method: "PUT",
        body: {
          title,
          description: description || null,
          auto_approve: autoApprove,
          public_register: publicRegister,
          opens_at: fromLagosInput(opensAt),
          closes_at: fromLagosInput(closesAt),
          fields: fields.map((f) => ({
            field_key: f.field_key,
            field_type: f.field_type,
            label: f.label,
            required: f.required,
            placeholder: f.placeholder || null,
            help_text: f.help_text || null,
            options: CHOICE.includes(f.field_type)
              ? f.optionsText
                  .split("\n")
                  .map((line) => line.trim())
                  .filter(Boolean)
                  .map((line) => ({ value: line.slice(0, 60), label: line }))
              : [],
            validation: f.validation,
            is_sensitive: f.is_sensitive,
          })),
        },
      }),
    onMutate: () => onSaved(false),
    onSuccess: (updated) => {
      onSaved(true);
      refresh(updated);
    },
  });

  const toggle = useMutation({
    mutationFn: (open: boolean) => api<FormOut>(`${base}/${open ? "open" : "close"}`, { method: "POST" }),
    onSuccess: (updated) => refresh(updated),
  });

  function update(uid: string, patch: Partial<Draft>) {
    setFields((all) => all.map((f) => (f.uid === uid ? { ...f, ...patch } : f)));
  }
  function move(uid: string, offset: number) {
    setFields((all) => {
      const index = all.findIndex((f) => f.uid === uid);
      const target = index + offset;
      if (target < 2 || target >= all.length) return all; // system fields stay first
      const next = [...all];
      [next[index], next[target]] = [next[target], next[index]];
      return next;
    });
  }
  function addField() {
    const uid = `new-${Date.now()}`;
    setFields((all) => [
      ...all,
      {
        field_key: "",
        field_type: newType,
        label: "",
        required: false,
        placeholder: null,
        help_text: null,
        options: [],
        validation: {},
        is_sensitive: null,
        system: false,
        uid,
        optionsText: "",
      },
    ]);
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    save.mutate();
  }

  const problems = save.error instanceof ApiError ? (save.error.details.problems as string[] | undefined) : undefined;
  const publicLink = `${typeof window === "undefined" ? "" : window.location.origin}${form.registration_path}`;

  return (
    <div className="space-y-6">
      {!registry && (
        <Alert tone="info" title={election.voting_mode === "OPEN" ? "Open voting" : "Choose a voting mode first"}>
          {election.voting_mode === "OPEN"
            ? "There is no registration in open mode. Students fill in these fields when they vote."
            : "Registration is used in Registry mode. Choose the voting mode in Settings."}
        </Alert>
      )}

      {registry && (
        <Card
          title="Registration"
          description="Students register with this form before voting. Registration closes automatically when voting opens."
          actions={
            <>
              <Badge tone={form.accepting ? "green" : form.status === "OPEN" ? "amber" : "gray"}>
                {form.accepting ? "Accepting registrations" : form.status === "OPEN" ? "Open (outside window)" : form.status.toLowerCase()}
              </Badge>
              {form.status !== "OPEN" ? (
                <Button onClick={() => toggle.mutate(true)} loading={toggle.isPending} disabled={!editable}>
                  Open registration
                </Button>
              ) : (
                <Button variant="secondary" onClick={() => toggle.mutate(false)} loading={toggle.isPending}>
                  Close registration
                </Button>
              )}
            </>
          }
        >
          {toggle.isError && <Alert tone="error">{errorMessage(toggle.error)}</Alert>}
          <Field label="Registration link for students" htmlFor="reg-link">
            <CopyField value={publicLink} label="Registration link" />
          </Field>
        </Card>
      )}

      <form onSubmit={submit} className="space-y-6" noValidate>
        {!editable && <Alert tone="info">The form is locked: voting has started or the election is no longer a draft.</Alert>}
        {form.locked && editable && (
          <Alert tone="warning" title="Students have already registered">
            You can relabel fields and add optional ones, but you cannot remove fields, change their type, or make them required.
          </Alert>
        )}
        {save.isError && (
          <Alert tone="error" title={errorMessage(save.error)}>
            {problems && (
              <ul className="list-disc pl-5">
                {problems.map((p) => (
                  <li key={p}>{p}</li>
                ))}
              </ul>
            )}
          </Alert>
        )}
        {saved && !save.isError && <Alert tone="success">Form saved.</Alert>}

        <fieldset disabled={!editable} className="space-y-6">
          <Card title="Form details">
            <div className="grid gap-4">
              <Field label="Title" htmlFor="f-title">
                <Input id="f-title" value={title} onChange={(e) => setTitle(e.target.value)} />
              </Field>
              <Field label="Instructions for students (optional)" htmlFor="f-desc">
                <Textarea id="f-desc" rows={3} value={description} onChange={(e) => setDescription(e.target.value)} />
              </Field>
              {registry && (
                <>
                  <div className="grid gap-4 sm:grid-cols-2">
                    <Field label="Registration opens (optional, WAT)" htmlFor="f-opens">
                      <Input id="f-opens" type="datetime-local" value={opensAt} onChange={(e) => setOpensAt(e.target.value)} />
                    </Field>
                    <Field label="Registration closes (optional, WAT)" htmlFor="f-closes" hint="Must be before voting opens.">
                      <Input id="f-closes" type="datetime-local" value={closesAt} onChange={(e) => setClosesAt(e.target.value)} />
                    </Field>
                  </div>
                  <label className="flex items-start gap-2 text-sm text-neutral-700">
                    <input type="checkbox" className="mt-0.5 size-4 accent-brand-700" checked={autoApprove} onChange={(e) => setAutoApprove(e.target.checked)} />
                    <span>
                      Approve valid registrations automatically.{" "}
                      <span className="text-neutral-600">
                        Off by default: reviewing each registration helps catch fake or duplicate entries, because the platform cannot check
                        the university&apos;s student records.
                      </span>
                    </span>
                  </label>
                  <label className="flex items-start gap-2 text-sm text-neutral-700">
                    <input type="checkbox" className="mt-0.5 size-4 accent-brand-700" checked={publicRegister} onChange={(e) => setPublicRegister(e.target.checked)} />
                    <span>
                      Publish the list of approved matric numbers (no names) until voting starts.{" "}
                      <span className="text-neutral-600">Lets students spot fake registrations and object before the vote.</span>
                    </span>
                  </label>
                </>
              )}
            </div>
          </Card>

          <Card title="Fields" description="Matric number and full name are always asked. Add what else your department needs.">
            <ol className="space-y-4">
              {fields.map((f, index) => (
                <li key={f.uid} className="rounded-lg p-4 ring-1 ring-neutral-300/70">
                  <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
                    <span className="text-sm font-medium text-neutral-900">
                      {f.label || "New field"} <span className="text-neutral-600">· {TYPE_LABELS[f.field_type]}</span>
                      {f.system && <Badge tone="gray">required by the platform</Badge>}
                    </span>
                    {!f.system && (
                      <span className="flex gap-1">
                        <Button type="button" variant="ghost" aria-label="Move up" disabled={index <= 2} onClick={() => move(f.uid, -1)}>
                          ↑
                        </Button>
                        <Button type="button" variant="ghost" aria-label="Move down" disabled={index === fields.length - 1} onClick={() => move(f.uid, 1)}>
                          ↓
                        </Button>
                        <Button type="button" variant="ghost" onClick={() => setFields((all) => all.filter((x) => x.uid !== f.uid))}>
                          Remove
                        </Button>
                      </span>
                    )}
                  </div>
                  <div className="grid gap-3 sm:grid-cols-2">
                    <Field label="Question" htmlFor={`label-${f.uid}`}>
                      <Input
                        id={`label-${f.uid}`}
                        value={f.label}
                        onChange={(e) =>
                          update(f.uid, {
                            label: e.target.value,
                            // New fields get a key from their first label.
                            ...(f.uid.startsWith("new-") && !RESERVED.includes(f.field_key) ? { field_key: slugify(e.target.value) } : {}),
                          })
                        }
                      />
                    </Field>
                    {!f.system && (
                      <Field label="Answer type" htmlFor={`type-${f.uid}`}>
                        <Select
                          id={`type-${f.uid}`}
                          className="w-full"
                          value={f.field_type}
                          onChange={(e) => update(f.uid, { field_type: e.target.value as FieldType })}
                        >
                          {Object.entries(TYPE_LABELS).map(([value, label]) => (
                            <option key={value} value={value}>
                              {label}
                            </option>
                          ))}
                        </Select>
                      </Field>
                    )}
                    <Field label="Placeholder (optional)" htmlFor={`ph-${f.uid}`}>
                      <Input id={`ph-${f.uid}`} value={f.placeholder ?? ""} onChange={(e) => update(f.uid, { placeholder: e.target.value })} />
                    </Field>
                    <Field label="Help text (optional)" htmlFor={`help-${f.uid}`}>
                      <Input id={`help-${f.uid}`} value={f.help_text ?? ""} onChange={(e) => update(f.uid, { help_text: e.target.value })} />
                    </Field>
                    {CHOICE.includes(f.field_type) && !f.system && (
                      <div className="sm:col-span-2">
                        <Field label="Options (one per line)" htmlFor={`opt-${f.uid}`}>
                          <Textarea
                            id={`opt-${f.uid}`}
                            rows={4}
                            placeholder={"100 Level\n200 Level\n300 Level"}
                            value={f.optionsText}
                            onChange={(e) => update(f.uid, { optionsText: e.target.value })}
                          />
                        </Field>
                      </div>
                    )}
                    {!f.system && (
                      <div className="flex flex-wrap gap-4 text-sm text-neutral-700 sm:col-span-2">
                        <label className="flex items-center gap-2">
                          <input type="checkbox" className="accent-brand-700" checked={f.required} onChange={(e) => update(f.uid, { required: e.target.checked })} />
                          Required
                        </label>
                        <label className="flex items-center gap-2">
                          <input
                            type="checkbox"
                            className="accent-brand-700"
                            checked={f.is_sensitive ?? ["PHONE", "EMAIL"].includes(f.field_type)}
                            onChange={(e) => update(f.uid, { is_sensitive: e.target.checked })}
                          />
                          Private (hidden in lists and exports unless revealed)
                        </label>
                        <span className="text-xs text-neutral-500">key: {f.field_key || "—"}</span>
                      </div>
                    )}
                  </div>
                </li>
              ))}
            </ol>
            <div className="mt-4 flex flex-wrap items-center gap-2">
              <Select aria-label="New field type" value={newType} onChange={(e) => setNewType(e.target.value as FieldType)}>
                {Object.entries(TYPE_LABELS).map(([value, label]) => (
                  <option key={value} value={value}>
                    {label}
                  </option>
                ))}
              </Select>
              <Button type="button" variant="secondary" onClick={addField}>
                Add field
              </Button>
              <span className="text-xs text-neutral-600">Tip: a field with the key “level” is used to filter voters by level.</span>
            </div>
          </Card>
        </fieldset>

        {editable && (
          <div className="sticky bottom-0 border-t border-neutral-200 bg-neutral-50/95 py-3">
            <Button type="submit" loading={save.isPending}>
              Save form
            </Button>
          </div>
        )}
      </form>
    </div>
  );
}
