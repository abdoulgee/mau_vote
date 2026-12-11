"use client";

import { useMutation } from "@tanstack/react-query";
import { useParams } from "next/navigation";
import { useState, type FormEvent } from "react";

import { Alert, BackLink, Button, Field, Input } from "@/components/ui";
import { api, errorMessage, type StatusLookupOut } from "@/lib/api";

const MESSAGES: Record<string, { tone: "success" | "info" | "error"; title: string; text: string }> = {
  ELIGIBLE: { tone: "success", title: "Approved", text: "You can vote when voting opens." },
  PENDING: { tone: "info", title: "Waiting for approval", text: "The ELCOM has not reviewed your registration yet." },
  REJECTED: { tone: "error", title: "Not approved", text: "Contact your ELCOM if you think this is a mistake." },
};

export function StatusCheck() {
  const { slug } = useParams<{ slug: string }>();
  const [matric, setMatric] = useState("");
  const [code, setCode] = useState("");
  const lookup = useMutation({
    mutationFn: () =>
      api<StatusLookupOut>(`/public/elections/${slug}/registrations/status`, {
        method: "POST",
        body: { matric, voting_code: code },
      }),
  });

  function submit(event: FormEvent) {
    event.preventDefault();
    lookup.mutate();
  }

  const result = lookup.data;
  const message = result ? MESSAGES[result.status] : null;

  return (
    <>
      <BackLink href={`/e/${slug}`}>Election page</BackLink>
      <h1 className="mt-6 font-display text-[1.875rem] leading-[1.08] font-semibold tracking-[-0.03em] text-neutral-950">Check your registration</h1>
      <p className="mt-1.5 text-[0.9375rem] text-neutral-600">Enter the matric number and voting code you registered with.</p>
      <form onSubmit={submit} className="mt-6 space-y-5 rounded-[28px] bg-surface p-5 shadow-card sm:p-6" noValidate>
        {lookup.isError && <Alert tone="error">{errorMessage(lookup.error)}</Alert>}
        {result && message && (
          <Alert tone={message.tone} title={`${message.title} — ${result.full_name}`}>
            {result.has_voted ? "You have already voted." : message.text}
            {result.rejection_reason && <p className="mt-1">Reason: {result.rejection_reason}</p>}
          </Alert>
        )}
        <Field label="Matric number" htmlFor="s-matric">
          <Input id="s-matric" autoCapitalize="characters" value={matric} onChange={(e) => setMatric(e.target.value)} />
        </Field>
        <Field label="Voting code" htmlFor="s-code" hint="For example K7QM-4XPD-2NRA">
          <Input id="s-code" className="font-mono tracking-[0.04em] uppercase" autoComplete="off" value={code} onChange={(e) => setCode(e.target.value)} />
        </Field>
        <Button type="submit" variant="light" className="min-h-14 w-full text-base sm:min-h-12" loading={lookup.isPending} disabled={!matric || code.length < 8}>
          Check status
        </Button>
        <p className="border-t border-neutral-950/[0.06] pt-5 text-[0.8125rem] text-neutral-600">
          Lost your voting code? Ask the ELCOM in person. After checking your identity they can issue a new code, and the old one stops
          working.
        </p>
      </form>
    </>
  );
}
