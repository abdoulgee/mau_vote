"use client";

import { useMutation } from "@tanstack/react-query";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useState, type FormEvent } from "react";

import { Alert, Button, Field, Input } from "@/components/ui";
import { api, errorMessage } from "@/lib/api";

const MIN_LENGTH = 12;

export function SetPasswordForm() {
  const { token } = useParams<{ token: string }>();
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [touched, setTouched] = useState(false);

  const save = useMutation({
    mutationFn: () =>
      api<void>("/auth/reset-password", {
        method: "POST",
        body: { token, new_password: password },
      }),
  });

  const mismatch = touched && confirm !== password ? "The passwords do not match." : null;
  const tooShort =
    touched && password.length < MIN_LENGTH ? `Use at least ${MIN_LENGTH} characters.` : null;

  function submit(event: FormEvent) {
    event.preventDefault();
    setTouched(true);
    if (password.length >= MIN_LENGTH && password === confirm) save.mutate();
  }

  if (save.isSuccess) {
    return (
      <div className="space-y-4">
        <Alert tone="success" title="Password saved">
          Any previous sessions on this account have been signed out.
        </Alert>
        <Link
          href="/login"
          className="inline-flex w-full justify-center rounded-md bg-emerald-700 px-4 py-2 text-sm font-medium text-white hover:bg-emerald-800"
        >
          Continue to sign in
        </Link>
      </div>
    );
  }

  return (
    <form onSubmit={submit} className="space-y-5" noValidate>
      {save.isError && <Alert tone="error">{errorMessage(save.error)}</Alert>}
      <Field
        label="New password"
        htmlFor="new-password"
        hint={`At least ${MIN_LENGTH} characters. A short sentence is easy to remember and hard to guess.`}
        error={tooShort}
      >
        <Input
          id="new-password"
          type="password"
          autoComplete="new-password"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
        />
      </Field>
      <Field label="Confirm password" htmlFor="confirm-password" error={mismatch}>
        <Input
          id="confirm-password"
          type="password"
          autoComplete="new-password"
          value={confirm}
          onChange={(e) => setConfirm(e.target.value)}
        />
      </Field>
      <Button type="submit" className="w-full" loading={save.isPending}>
        Save password
      </Button>
    </form>
  );
}
