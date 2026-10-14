"use client";

import { useMutation } from "@tanstack/react-query";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useState, type FormEvent } from "react";

import { Alert, Button, Field, Input } from "@/components/ui";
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
      <Link href={`/e/${slug}`} className="text-sm text-emerald-700 hover:underline">
        ← Election page
      </Link>
      <h1 className="mt-4 text-2xl font-semibold tracking-tight text-slate-900">Check your registration</h1>
      <form onSubmit={submit} className="mt-6 space-y-4 rounded-lg bg-white p-5 shadow-sm ring-1 ring-slate-200" noValidate>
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
        <Field label="Voting code" htmlFor="s-code" hint="The code you received when you registered, e.g. K7QM-4XPD-2NRA.">
          <Input id="s-code" className="font-mono uppercase" autoComplete="off" value={code} onChange={(e) => setCode(e.target.value)} />
        </Field>
        <Button type="submit" className="w-full" loading={lookup.isPending} disabled={!matric || code.length < 8}>
          Check status
        </Button>
        <p className="text-sm text-slate-600">
          Lost your voting code? Ask the ELCOM in person. After checking your identity they can issue a new code, and the old one stops
          working.
        </p>
      </form>
    </>
  );
}
