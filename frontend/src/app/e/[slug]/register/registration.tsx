"use client";

import { useMutation, useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useState, type FormEvent } from "react";

import { cleanAnswers, FormFields, type Answers } from "@/components/form-fields";
import { Turnstile } from "@/components/turnstile";
import { Icon } from "@/components/icons";
import { Perforation } from "@/components/illustrations";
import { Alert, BackLink, Button, Loading, buttonClass } from "@/components/ui";
import { api, ApiError, errorMessage, type PublicFormOut, type RegistrationOut } from "@/lib/api";
import { formatDateTime } from "@/lib/format";
import { copyText } from "@/lib/clipboard";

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
      {/* A draft election has no public page yet; only its registration link works. */}
      {f.election_status === "DRAFT" ? (
        <p className="text-sm font-medium text-neutral-950">{f.election_title}</p>
      ) : (
        <BackLink href={`/e/${slug}`}>{f.election_title}</BackLink>
      )}
      <p className="mt-6 text-sm text-neutral-600">
        {f.department_name} · {f.management_name} ELCOM
      </p>
      <h1 className="mt-1 font-display text-[1.875rem] leading-[1.08] font-semibold tracking-[-0.03em] text-neutral-950">{f.title}</h1>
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
        <form onSubmit={submit} className="mt-6 space-y-6 rounded-[28px] bg-surface p-5 shadow-card sm:p-6" noValidate>
          {register.isError && <Alert tone="error">{errorMessage(register.error)}</Alert>}
          <FormFields
            fields={f.fields}
            answers={answers}
            errors={fieldErrors}
            onChange={(key, value) => setAnswers((a) => ({ ...a, [key]: value }))}
          />
          <Turnstile onToken={setHuman} />
          <p className="flex gap-2 text-[0.8125rem] text-neutral-600">
            <Icon name="lock" className="mt-px size-4 shrink-0 text-neutral-500" />
            Your details are used only for this election. You will receive a voting code: keep it private.
          </p>
          <Button type="submit" variant="light" className="min-h-14 w-full text-base sm:min-h-12" loading={register.isPending}>
            Register
          </Button>
          <p className="flex flex-wrap justify-center gap-x-4 gap-y-1 border-t border-neutral-950/[0.06] pt-5 text-sm">
            <Link href={`/e/${slug}/status`} className="font-medium text-brand-600 hover:text-brand-800">
              Already registered? Check your status
            </Link>
            <Link href={`/e/${slug}/register-list`} className="font-medium text-brand-600 hover:text-brand-800">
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
    <div className="animate-rise space-y-6">
      <div>
        <h1 className="font-display text-[1.875rem] leading-[1.08] font-semibold tracking-[-0.03em] text-neutral-950">You are registered</h1>
        <p className="mt-1.5 text-[0.9375rem] text-neutral-600">Save your voting code now. It will not be shown again.</p>
      </div>

      {/* The stub a student keeps: like the tear-off part of a ballot. */}
      <div className="rounded-[28px] bg-brand-500 text-white">
        <div className="px-5 pt-5 pb-4 sm:px-6 sm:pt-6">
          <p className="text-xs font-semibold text-white/75">Voting code</p>
          <p className="mt-2 font-mono text-[1.5rem] leading-tight tracking-[0.03em] break-all text-white select-all sm:text-[1.75rem]">
            {result.voting_code}
          </p>
          <div className="mt-5 grid grid-cols-2 gap-2 sm:flex">
            <Button variant="light" onClick={async () => setCopied(await copyText(result.voting_code))}>
              <Icon name={copied ? "check" : "copy"} className="size-4" />
              {copied ? "Copied" : "Copy"}
            </Button>
            <Button variant="dark" onClick={download}>
              <Icon name="download" className="size-4" />
              Download
            </Button>
          </div>
        </div>
        <Perforation notch="bg-neutral-100" />
        <dl className="grid grid-cols-2 gap-4 px-5 pt-3 pb-5 text-sm sm:px-6 sm:pb-6">
          <div className="min-w-0">
            <dt className="text-xs font-medium text-white/70">Name</dt>
            <dd className="truncate font-semibold">{result.full_name}</dd>
          </div>
          <div className="min-w-0">
            <dt className="text-xs font-medium text-white/70">Matric number</dt>
            <dd className="truncate font-mono">{result.matric}</dd>
          </div>
        </dl>
      </div>

      <Alert tone="warning" title="Keep this code private">
        You need it, with your matric number, to vote. Anyone with your code and matric number can vote as you. If you lose it, your ELCOM
        can issue a new one after checking your identity.
      </Alert>
      {result.status === "PENDING" ? (
        <Alert tone="info" title="Waiting for ELCOM approval">
          You can check your registration status any time.
        </Alert>
      ) : (
        <Alert tone="success" title="Your registration is approved">
          You can vote when voting opens.
        </Alert>
      )}
      <Link
        href={`/e/${slug}/status`}
        className="flex min-h-11 items-center justify-center text-sm font-medium text-brand-600 hover:text-brand-800"
      >
        Check registration status
      </Link>
    </div>
  );
}
