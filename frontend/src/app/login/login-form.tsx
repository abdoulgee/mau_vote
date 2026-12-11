"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useRouter, useSearchParams } from "next/navigation";
import { useState, type FormEvent } from "react";

import { Alert, Button, Field, Input } from "@/components/ui";
import { api, ApiError, errorMessage, type Me } from "@/lib/api";
import { homeFor, safeNext } from "@/lib/auth";

export function LoginForm() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const queryClient = useQueryClient();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [code, setCode] = useState("");
  const [needsCode, setNeedsCode] = useState(false);

  const login = useMutation({
    mutationFn: () =>
      api<Me>("/auth/login", {
        method: "POST",
        body: { username, password, totp_code: needsCode ? code : null },
      }),
    onSuccess: (me) => {
      queryClient.setQueryData(["me"], me);
      const next = safeNext(searchParams.get("next"));
      const destination = next && next.startsWith(homeFor(me.role)) ? next : homeFor(me.role);
      router.replace(destination);
    },
    onError: (error) => {
      // Second step: the password was right; ask for the authenticator code.
      if (error instanceof ApiError && (error.code === "TOTP_REQUIRED" || error.code === "INVALID_TOTP")) {
        setNeedsCode(true);
        setCode("");
        return;
      }
      setPassword("");
      setNeedsCode(false);
    },
  });

  function submit(event: FormEvent) {
    event.preventDefault();
    login.mutate();
  }

  return (
    <form onSubmit={submit} className="space-y-5" noValidate>
      {login.isError && !(login.error instanceof ApiError && login.error.code === "TOTP_REQUIRED") && (
        <Alert tone="error">{errorMessage(login.error)}</Alert>
      )}
      <Field label="Username" htmlFor="username">
        <Input
          id="username"
          name="username"
          autoComplete="username"
          autoCapitalize="none"
          spellCheck={false}
          required
          value={username}
          onChange={(e) => setUsername(e.target.value)}
        />
      </Field>
      <Field label="Password" htmlFor="password">
        <Input
          id="password"
          name="password"
          type="password"
          autoComplete="current-password"
          required
          value={password}
          onChange={(e) => setPassword(e.target.value)}
        />
      </Field>
      {needsCode && (
        <Field label="Authenticator code" htmlFor="totp" hint="The 6-digit code from your authenticator app">
          <Input
            id="totp"
            inputMode="numeric"
            autoComplete="one-time-code"
            autoFocus
            maxLength={8}
            className="font-mono tracking-widest"
            value={code}
            onChange={(e) => setCode(e.target.value.replace(/\D/g, ""))}
          />
        </Field>
      )}
      <Button
        type="submit"
        variant="dark"
        className="min-h-14 w-full text-base sm:min-h-12"
        loading={login.isPending}
        disabled={!username || !password || (needsCode && code.length < 6)}
      >
        Sign in
      </Button>
      <p className="border-t border-neutral-950/[0.06] pt-4 text-[0.8125rem] text-neutral-600">
        Forgot your password? Ask the System Administrator for a reset link.
      </p>
    </form>
  );
}
