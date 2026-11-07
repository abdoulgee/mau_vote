"use client";

import { useMutation } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";

import { Avatar } from "@/components/elections";
import { Alert, Button, Field, Input, Select, Textarea } from "@/components/ui";
import { api, errorMessage, type CandidateOut, type ElectionDetail } from "@/lib/api";
import { useRefreshElection } from "@/lib/elections";

/** Create (no `candidate`) or edit a candidate, including photo and position. */
export function CandidateEditor({
  election,
  positionId,
  candidate,
  onDone,
}: {
  election: ElectionDetail;
  positionId: string;
  candidate?: CandidateOut;
  onDone: () => void;
}) {
  const refresh = useRefreshElection("elcom", election.id);
  const base = `/elcom/elections/${election.id}/candidates`;
  const [fullName, setFullName] = useState(candidate?.full_name ?? "");
  const [ballotName, setBallotName] = useState(candidate?.ballot_name ?? "");
  const [matric, setMatric] = useState(candidate?.matric ?? "");
  const [level, setLevel] = useState(candidate?.level ?? "");
  const [manifesto, setManifesto] = useState(candidate?.manifesto ?? "");
  const [position, setPosition] = useState(positionId);
  const [photo, setPhoto] = useState<File | null>(null);

  const save = useMutation({
    mutationFn: async () => {
      const body = {
        full_name: fullName,
        ballot_name: ballotName || null,
        matric: matric || null,
        level: level || null,
        manifesto: manifesto || null,
        position_id: position,
      };
      const saved = candidate
        ? await api<CandidateOut>(`${base}/${candidate.id}`, { method: "PATCH", body })
        : await api<CandidateOut>(base, { method: "POST", body });
      if (photo) {
        const form = new FormData();
        form.append("photo", photo);
        await api<CandidateOut>(`${base}/${saved.id}/photo`, { method: "PUT", form });
      }
    },
    onSuccess: () => {
      refresh();
      onDone();
    },
    // A failed photo upload after a successful save still changed data.
    onError: () => refresh(),
  });

  const remove = useMutation({
    mutationFn: () => api<void>(`${base}/${candidate!.id}`, { method: "DELETE" }),
    onSuccess: () => {
      refresh();
      onDone();
    },
  });

  const removePhoto = useMutation({
    mutationFn: () => api<CandidateOut>(`${base}/${candidate!.id}/photo`, { method: "DELETE" }),
    onSuccess: () => refresh(),
  });

  function submit(event: FormEvent) {
    event.preventDefault();
    save.mutate();
  }

  const key = candidate?.id ?? `new-${positionId}`;
  const error = save.error ?? remove.error ?? removePhoto.error;

  return (
    <form onSubmit={submit} className="grid gap-3 rounded-md bg-neutral-50 p-4 sm:grid-cols-2" noValidate>
      {error && (
        <div className="sm:col-span-2">
          <Alert tone="error">{errorMessage(error)}</Alert>
        </div>
      )}
      <Field label="Full name" htmlFor={`name-${key}`}>
        <Input id={`name-${key}`} value={fullName} onChange={(e) => setFullName(e.target.value)} />
      </Field>
      <Field label="Name on ballot (optional)" htmlFor={`ballot-${key}`} hint="e.g. a popular nickname">
        <Input id={`ballot-${key}`} value={ballotName} onChange={(e) => setBallotName(e.target.value)} />
      </Field>
      <Field
        label="Matric number (optional)"
        htmlFor={`matric-${key}`}
        hint={`Must be a ${election.accepted_codes.join("/")} matric number. Not shown to the public.`}
      >
        <Input
          id={`matric-${key}`}
          placeholder={`${election.department_code}/23U/2032`}
          value={matric}
          onChange={(e) => setMatric(e.target.value)}
        />
      </Field>
      <Field label="Level (optional)" htmlFor={`level-${key}`}>
        <Input id={`level-${key}`} placeholder="300" value={level} onChange={(e) => setLevel(e.target.value)} />
      </Field>
      <div className="sm:col-span-2">
        <Field label="Manifesto (optional)" htmlFor={`manifesto-${key}`} hint="Plain text, up to 5,000 characters.">
          <Textarea
            id={`manifesto-${key}`}
            rows={4}
            maxLength={5000}
            value={manifesto}
            onChange={(e) => setManifesto(e.target.value)}
          />
        </Field>
      </div>
      <Field label="Photo (optional)" htmlFor={`photo-${key}`} hint="JPEG, PNG or WebP, up to 2 MB.">
        <div className="flex items-center gap-3">
          {candidate?.photo_url && !photo && <Avatar name={fullName} photoUrl={candidate.photo_url} size={40} />}
          <input
            id={`photo-${key}`}
            type="file"
            accept="image/jpeg,image/png,image/webp"
            className="text-sm"
            onChange={(e) => setPhoto(e.target.files?.[0] ?? null)}
          />
        </div>
      </Field>
      {candidate && (
        <Field label="Position" htmlFor={`position-${key}`}>
          <Select id={`position-${key}`} value={position} onChange={(e) => setPosition(e.target.value)}>
            {election.positions.map((p) => (
              <option key={p.id} value={p.id}>
                {p.title}
              </option>
            ))}
          </Select>
        </Field>
      )}
      <div className="flex flex-wrap gap-2 sm:col-span-2">
        <Button type="submit" loading={save.isPending} disabled={fullName.trim().length < 2}>
          {candidate ? "Save candidate" : "Add candidate"}
        </Button>
        <Button type="button" variant="secondary" onClick={onDone}>
          Cancel
        </Button>
        {candidate?.photo_url && (
          <Button type="button" variant="ghost" loading={removePhoto.isPending} onClick={() => removePhoto.mutate()}>
            Remove photo
          </Button>
        )}
        {candidate && (
          <Button type="button" variant="ghost" loading={remove.isPending} onClick={() => remove.mutate()}>
            Remove candidate
          </Button>
        )}
      </div>
    </form>
  );
}
