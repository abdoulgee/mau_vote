"use client";

import { useMutation, useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useState, type FormEvent } from "react";

import { cleanAnswers, FormFields, type Answers } from "@/components/form-fields";
import { Turnstile } from "@/components/turnstile";
import { Alert, Button, Loading, buttonClass } from "@/components/ui";
import { api, ApiError, errorMessage, type PublicFormOut, type RegistrationOut } from "@/lib/api";
import { formatDateTime } from "@/lib/format";

export function Registration() {
  const { slug } = useParams<{ slug: string }>();
  const [answers, setAnswers] = useState<Answers>({});
  const [human, setHuman] = useState<string | null>(null);
  const form = useQuery({
    queryKey: ["public", "registration-form", slug],
    queryFn: () => api<PublicFormOut>(`/public/elections/${slug}/registration-form`),
    retry: false,
  });
  const register = useMutation({
    mutationFn: () =>
      api<RegistrationOut>(`/public/elections/${slug}/registrations`, {
        method: "POST",
        body: { answers: cleanAnswers(answers), turnstile_token: human },
      }),
  });

  if (form.isPending) return <Loading />;
  if (form.isError) {
    return (
      <div className="space-y-4">
        <Alert tone="info" title="Registration is not open">
          Registration for this election is closed or has not started. If you think it should be open, check the link you were given or
          ask your ELCOM.
        </Alert>
        <Link href={`/e/${slug}`} className={buttonClass("secondary", "w-full sm:w-auto")}>
          Go to the election page
        </Link>
      </div>
    );
  }
  const f = form.data;

  if (register.isSuccess) return <Success slug={slug} result={register.data} />;

  const fieldErrors =
    register.error instanceof ApiError ? ((register.error.details.fields as Record<string, string>) ?? {}) : {};

  function submit(event: FormEvent) {
    event.preventDefault();
    register.mutate();
  }

  return (
    <>
      <Link href={`/e/${slug}`} className="text-sm text-brand-700 hover:underline">
        ← {f.election_title}
      </Link>
      <p className="mt-4 text-sm font-medium text-neutral-600">
        {f.department_name} · {f.management_name} ELCOM
      </p>
      <h1 className="mt-1 text-2xl font-semibold tracking-tight text-neutral-900">{f.title}</h1>
      {f.description && <p className="mt-3 whitespace-pre-line text-neutral-700">{f.description}</p>}

      {!f.accepting ? (
        <div className="mt-6">
          <Alert tone="info" title="Registration is closed">
            {f.opens_at && new Date(f.opens_at) > new Date()
              ? `Registration opens ${formatDateTime(f.opens_at)}.`
              : "Registration for this election is not open."}{" "}
            Already registered? <Link href={`/e/${slug}/status`} className="underline">Check your status</Link>.
          </Alert>
        </div>
      ) : (
        <form onSubmit={submit} className="mt-6 space-y-6 rounded-xl bg-white p-5 ring-1 ring-neutral-300/70" noValidate>
          {register.isError && <Alert tone="error">{errorMessage(register.error)}</Alert>}
          <FormFields
            fields={f.fields}
            answers={answers}
            errors={fieldErrors}
            onChange={(key, value) => setAnswers((a) => ({ ...a, [key]: value }))}
          />
          <Turnstile onToken={setHuman} />
          <p className="text-xs text-neutral-600">
            Your details are used only for this election. You will receive a voting code: keep it private.
          </p>
          <Button type="submit" className="w-full" loading={register.isPending}>
            Register
          </Button>
          <p className="text-center text-sm">
            <Link href={`/e/${slug}/status`} className="text-brand-700 hover:underline">
              Already registered? Check your status
            </Link>
            {" · "}
            <Link href={`/e/${slug}/register-list`} className="text-brand-700 hover:underline">
              Approved voter list
            </Link>
          </p>
        </form>
      )}
    </>
  );
}

function Success({ slug, result }: { slug: string; result: RegistrationOut }) {
  const [copied, setCopied] = useState(false);
  function download() {
    const text = `MAU VOTE voting code\nMatric: ${result.matric}\nName: ${result.full_name}\nCode: ${result.voting_code}\n\nKeep this private. You need it to vote.\n`;
    const url = URL.createObjectURL(new Blob([text], { type: "text/plain" }));
    const a = document.createElement("a");
    a.href = url;
    a.download = `voting-code-${result.matric.replaceAll("/", "-")}.txt`;
    a.click();
    URL.revokeObjectURL(url);
  }
  return (
    <div className="space-y-5">
      <h1 className="text-2xl font-semibold tracking-tight text-neutral-900">You are registered</h1>
      <p className="text-neutral-700">
        {result.full_name} · <span className="font-mono">{result.matric}</span>
      </p>
      <div className="rounded-xl bg-neutral-950 p-5 text-center text-white sm:p-6">
        <p className="text-sm font-medium text-brand-300">Your voting code</p>
        <p className="mt-2 font-mono text-[1.65rem] font-semibold tracking-wider break-all select-all sm:text-3xl sm:tracking-widest">
          {result.voting_code}
        </p>
        <div className="mt-4 grid grid-cols-2 gap-2 sm:flex sm:justify-center">
          <Button
            variant="secondary"
            onClick={async () => {
              await navigator.clipboard.writeText(result.voting_code);
              setCopied(true);
            }}
          >
            {copied ? "Copied" : "Copy"}
          </Button>
          <Button variant="secondary" onClick={download}>
            Download
          </Button>
        </div>
      </div>
      <Alert tone="warning" title="Save this code now. It will not be shown again.">
        You need it, with your matric number, to vote. Do not share it: anyone with your code and matric number can vote as you.
        If you lose it, your ELCOM can issue a new one after checking your identity.
      </Alert>
      {result.status === "PENDING" ? (
        <Alert tone="info">Your registration is waiting for ELCOM approval. You can check its status any time.</Alert>
      ) : (
        <Alert tone="success">Your registration is approved. You can vote when voting opens.</Alert>
      )}
      <Link href={`/e/${slug}/status`} className="block text-center text-sm font-medium text-brand-700 hover:underline">
        Check registration status
      </Link>
    </div>
  );
}
