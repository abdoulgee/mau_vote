"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useState, type FormEvent } from "react";

import { Icon } from "@/components/icons";
import { PhotoPicker } from "@/components/photo-picker";
import { Alert, Button, Card, Field, Input, Loading, PageHeader, Select, Textarea } from "@/components/ui";
import { personInitials } from "@/components/university";
import { api, errorMessage, type PersonGroup, type UniversityOut, type UniversityUpdate } from "@/lib/api";

const QUERY_KEY = ["admin", "university"];

const GROUPS: { value: PersonGroup; label: string }[] = [
  { value: "vice_chancellor", label: "Vice-Chancellor (feature card)" },
  { value: "principal_officer", label: "Principal officer (photo card)" },
  { value: "governance", label: "Chancellor / Council (name only)" },
];

// Local editing state: people not yet saved have no server id.
type DraftPerson = { key: string; id: string | null; name: string; role: string; group: PersonGroup; photo_url: string | null };
type DraftValue = { key: string; name: string; text: string };
type Draft = Omit<UniversityUpdate, "people" | "core_values" | "faculties" | "established"> & {
  established: string;
  faculties: string;
  core_values: DraftValue[];
  people: DraftPerson[];
};

let nextKey = 0;
const newKey = () => `k${nextKey++}`;

function toDraft(u: UniversityOut): Draft {
  return {
    name: u.name,
    former_name: u.former_name,
    established: String(u.established),
    motto: u.motto,
    location: u.location,
    address: u.address,
    email: u.email,
    website: u.website,
    vision: u.vision,
    mission: u.mission,
    about: u.about,
    faculties: u.faculties.join("\n"),
    core_values: u.core_values.map((v) => ({ key: newKey(), ...v })),
    people: u.people.map((p) => ({ key: newKey(), ...p })),
  };
}

function fromDraft(d: Draft): UniversityUpdate {
  return {
    ...d,
    established: Number(d.established),
    faculties: d.faculties
      .split("\n")
      .map((line) => line.trim())
      .filter(Boolean),
    core_values: d.core_values.filter((v) => v.name.trim() || v.text.trim()).map(({ name, text }) => ({ name, text })),
    people: d.people.map(({ id, name, role, group }) => ({ id, name, role, group })),
  };
}

export default function UniversityPage() {
  const profile = useQuery({ queryKey: QUERY_KEY, queryFn: () => api<UniversityOut>("/admin/university") });
  return (
    <>
      <PageHeader
        title="University"
        description="The Vice-Chancellor, principal officers and facts shown on the public home page. Update them whenever an office changes hands."
        actions={
          <Link href="/#leadership" target="_blank" className="inline-flex items-center gap-1.5 text-sm font-semibold text-brand-600 hover:underline">
            View on home page
            <Icon name="arrow" className="size-4" />
          </Link>
        }
      />
      {profile.isPending ? (
        <Loading />
      ) : profile.isError ? (
        <Alert tone="error">{errorMessage(profile.error)}</Alert>
      ) : (
        <Editor initial={profile.data} />
      )}
    </>
  );
}

function Editor({ initial }: { initial: UniversityOut }) {
  const queryClient = useQueryClient();
  const [draft, setDraft] = useState<Draft>(() => toDraft(initial));
  const [saved, setSaved] = useState<Draft>(draft);
  const dirty = JSON.stringify(fromDraft(draft)) !== JSON.stringify(fromDraft(saved));

  const save = useMutation({
    mutationFn: (body: UniversityUpdate) => api<UniversityOut>("/admin/university", { method: "PUT", body }),
    onSuccess: (updated) => {
      queryClient.setQueryData(QUERY_KEY, updated);
      queryClient.invalidateQueries({ queryKey: ["public", "university"] });
      const next = toDraft(updated);
      setDraft(next);
      setSaved(next);
    },
  });

  // Photos are saved straight away; only the photo of that person changes locally.
  function photoSaved(updated: UniversityOut) {
    queryClient.setQueryData(QUERY_KEY, updated);
    queryClient.invalidateQueries({ queryKey: ["public", "university"] });
    const photos = new Map(updated.people.map((p) => [p.id, p.photo_url]));
    const patch = (people: DraftPerson[]) => people.map((p) => (p.id && photos.has(p.id) ? { ...p, photo_url: photos.get(p.id)! } : p));
    setDraft((d) => ({ ...d, people: patch(d.people) }));
    setSaved((d) => ({ ...d, people: patch(d.people) }));
  }

  const set = <K extends keyof Draft>(key: K, value: Draft[K]) => setDraft((d) => ({ ...d, [key]: value }));
  const setPerson = (key: string, change: Partial<DraftPerson>) =>
    set("people", draft.people.map((p) => (p.key === key ? { ...p, ...change } : p)));
  const move = <T,>(list: T[], index: number, by: number): T[] => {
    const next = [...list];
    const [item] = next.splice(index, 1);
    next.splice(index + by, 0, item!);
    return next;
  };

  function submit(event: FormEvent) {
    event.preventDefault();
    save.mutate(fromDraft(draft));
  }

  return (
    <form onSubmit={submit} noValidate className="max-w-4xl space-y-6 pb-4">
      <Card
        title="Leadership"
        description="Shown in this order. Change a name or role in place when an office changes hands; the photo stays with the row until you replace it."
      >
        <ul className="space-y-3">
          {draft.people.map((person, i) => (
            <li key={person.key} className="rounded-3xl bg-neutral-50 p-4">
              <div className="flex flex-col gap-4 xl:flex-row">
                <div className="xl:w-80 xl:shrink-0">
                  {person.id ? (
                    <PersonPhoto person={person} onSaved={photoSaved} />
                  ) : (
                    <div className="flex items-center gap-3">
                      <span className="grid size-16 shrink-0 place-items-center rounded-2xl bg-neutral-200 font-display text-lg font-semibold text-neutral-600">
                        {personInitials(person.name) || "?"}
                      </span>
                      <p className="text-xs text-neutral-600">Save changes first, then add a photo.</p>
                    </div>
                  )}
                </div>
                <div className="grid min-w-0 flex-1 gap-3 sm:grid-cols-2">
                  <Field label="Full name with title" htmlFor={`name-${person.key}`}>
                    <Input id={`name-${person.key}`} value={person.name} onChange={(e) => setPerson(person.key, { name: e.target.value })} />
                  </Field>
                  <Field label="Office" htmlFor={`role-${person.key}`}>
                    <Input id={`role-${person.key}`} value={person.role} onChange={(e) => setPerson(person.key, { role: e.target.value })} />
                  </Field>
                  <Field label="Shown as" htmlFor={`group-${person.key}`}>
                    <Select
                      id={`group-${person.key}`}
                      className="sm:w-full"
                      value={person.group}
                      onChange={(e) => setPerson(person.key, { group: e.target.value as PersonGroup })}
                    >
                      {GROUPS.map((g) => (
                        <option key={g.value} value={g.value}>
                          {g.label}
                        </option>
                      ))}
                    </Select>
                  </Field>
                  <div className="flex items-end gap-1.5">
                    <IconButton label={`Move ${person.name || "person"} up`} icon="back" rotate disabled={i === 0} onClick={() => set("people", move(draft.people, i, -1))} />
                    <IconButton
                      label={`Move ${person.name || "person"} down`}
                      icon="arrow"
                      rotate
                      disabled={i === draft.people.length - 1}
                      onClick={() => set("people", move(draft.people, i, 1))}
                    />
                    <Button
                      type="button"
                      variant="dangerOutline"
                      className="ml-auto"
                      onClick={() => set("people", draft.people.filter((p) => p.key !== person.key))}
                    >
                      Remove
                    </Button>
                  </div>
                </div>
              </div>
            </li>
          ))}
        </ul>
        <Button
          type="button"
          variant="secondary"
          className="mt-4"
          onClick={() =>
            set("people", [...draft.people, { key: newKey(), id: null, name: "", role: "", group: "principal_officer", photo_url: null }])
          }
        >
          <Icon name="plus" className="size-4" />
          Add person
        </Button>
      </Card>

      <Card title="University details" description="The banner, the About card and the footer on the home page.">
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="Name" htmlFor="u-name">
            <Input id="u-name" value={draft.name} onChange={(e) => set("name", e.target.value)} />
          </Field>
          <Field label="Former name" htmlFor="u-former">
            <Input id="u-former" value={draft.former_name} onChange={(e) => set("former_name", e.target.value)} />
          </Field>
          <Field label="Year established" htmlFor="u-year">
            <Input id="u-year" type="number" inputMode="numeric" value={draft.established} onChange={(e) => set("established", e.target.value)} />
          </Field>
          <Field label="Motto" htmlFor="u-motto">
            <Input id="u-motto" value={draft.motto} onChange={(e) => set("motto", e.target.value)} />
          </Field>
          <Field label="Postal address" htmlFor="u-address">
            <Input id="u-address" value={draft.address} onChange={(e) => set("address", e.target.value)} />
          </Field>
          <Field label="Email" htmlFor="u-email">
            <Input id="u-email" type="email" value={draft.email} onChange={(e) => set("email", e.target.value)} />
          </Field>
          <Field label="Website" htmlFor="u-website" hint="Must start with https://">
            <Input id="u-website" type="url" value={draft.website} onChange={(e) => set("website", e.target.value)} />
          </Field>
          <Field label="Location" htmlFor="u-location">
            <Input id="u-location" value={draft.location} onChange={(e) => set("location", e.target.value)} />
          </Field>
        </div>
        <div className="mt-4 grid gap-4">
          <Field label="About the university" htmlFor="u-about" hint="Leave a blank line between paragraphs.">
            <Textarea id="u-about" rows={7} value={draft.about} onChange={(e) => set("about", e.target.value)} />
          </Field>
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label="Vision" htmlFor="u-vision">
              <Textarea id="u-vision" rows={3} value={draft.vision} onChange={(e) => set("vision", e.target.value)} />
            </Field>
            <Field label="Mission" htmlFor="u-mission">
              <Textarea id="u-mission" rows={3} value={draft.mission} onChange={(e) => set("mission", e.target.value)} />
            </Field>
          </div>
          <Field label="Faculties, colleges and schools" htmlFor="u-faculties" hint="One per line.">
            <Textarea id="u-faculties" rows={6} value={draft.faculties} onChange={(e) => set("faculties", e.target.value)} />
          </Field>
        </div>
      </Card>

      <Card title="Core values" description="Up to eight, shown as coloured cards.">
        <ul className="space-y-3">
          {draft.core_values.map((value) => (
            <li key={value.key} className="grid gap-3 rounded-3xl bg-neutral-50 p-4 sm:grid-cols-[12rem_1fr_auto] sm:items-end">
              <Field label="Value" htmlFor={`v-name-${value.key}`}>
                <Input
                  id={`v-name-${value.key}`}
                  value={value.name}
                  onChange={(e) => set("core_values", draft.core_values.map((v) => (v.key === value.key ? { ...v, name: e.target.value } : v)))}
                />
              </Field>
              <Field label="Meaning" htmlFor={`v-text-${value.key}`}>
                <Input
                  id={`v-text-${value.key}`}
                  value={value.text}
                  onChange={(e) => set("core_values", draft.core_values.map((v) => (v.key === value.key ? { ...v, text: e.target.value } : v)))}
                />
              </Field>
              <Button type="button" variant="dangerOutline" onClick={() => set("core_values", draft.core_values.filter((v) => v.key !== value.key))}>
                Remove
              </Button>
            </li>
          ))}
        </ul>
        {draft.core_values.length < 8 && (
          <Button
            type="button"
            variant="secondary"
            className="mt-4"
            onClick={() => set("core_values", [...draft.core_values, { key: newKey(), name: "", text: "" }])}
          >
            <Icon name="plus" className="size-4" />
            Add value
          </Button>
        )}
      </Card>

      {/* Save bar, above the phone tab bar */}
      <div className="sticky bottom-[calc(6.5rem+env(safe-area-inset-bottom))] z-10 -mx-4 bg-neutral-100/90 px-4 py-3 backdrop-blur-md sm:mx-0 sm:rounded-full sm:px-3 md:bottom-4">
        {save.isError && (
          <div className="mb-3">
            <Alert tone="error">{errorMessage(save.error)}</Alert>
          </div>
        )}
        <div className="flex flex-wrap items-center gap-3">
          <Button type="submit" loading={save.isPending} disabled={!dirty}>
            Save changes
          </Button>
          {dirty ? (
            <>
              <Button type="button" variant="ghost" disabled={save.isPending} onClick={() => setDraft(saved)}>
                Discard
              </Button>
              <span className="text-sm text-neutral-600">Unsaved changes</span>
            </>
          ) : (
            save.isSuccess && <span className="text-sm font-medium text-emerald-700">Saved. The home page shows the new details.</span>
          )}
        </div>
      </div>
    </form>
  );
}

function PersonPhoto({ person, onSaved }: { person: DraftPerson; onSaved: (u: UniversityOut) => void }) {
  const url = `/admin/university/people/${person.id}/photo`;
  const upload = useMutation({
    mutationFn: (file: File) => {
      const form = new FormData();
      form.append("photo", file);
      return api<UniversityOut>(url, { method: "PUT", form });
    },
    onSuccess: onSaved,
  });
  const remove = useMutation({ mutationFn: () => api<UniversityOut>(url, { method: "DELETE" }), onSuccess: onSaved });
  const error = upload.error ?? remove.error;

  return (
    <div className="space-y-2">
      <PhotoPicker
        id={`photo-${person.key}`}
        name={person.name || "this person"}
        label="Portrait"
        currentUrl={person.photo_url}
        value={null}
        onChange={(file) => file && upload.mutate(file)}
        onRemoveCurrent={person.photo_url ? () => remove.mutate() : undefined}
        removing={remove.isPending}
      />
      {upload.isPending && <p className="text-xs text-neutral-600">Uploading…</p>}
      {error && <Alert tone="error">{errorMessage(error)}</Alert>}
    </div>
  );
}

function IconButton({
  label,
  icon,
  rotate,
  disabled,
  onClick,
}: {
  label: string;
  icon: "back" | "arrow";
  rotate?: boolean;
  disabled?: boolean;
  onClick: () => void;
}) {
  return (
    <button
      type="button"
      aria-label={label}
      title={label}
      disabled={disabled}
      onClick={onClick}
      className="grid size-12 shrink-0 place-items-center rounded-full bg-surface text-neutral-800 shadow-card disabled:opacity-30 sm:size-11"
    >
      <Icon name={icon} className={`size-[18px] ${rotate ? "rotate-90" : ""}`} />
    </button>
  );
}
