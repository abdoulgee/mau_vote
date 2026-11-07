"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import QRCode from "qrcode";
import { useState, type FormEvent } from "react";

import { api, errorMessage, type SessionOut } from "@/lib/api";
import { useMe } from "@/lib/auth";
import { formatDateTime, formatRelative } from "@/lib/format";

import { Alert, Badge, Button, Card, Field, Input, Loading } from "./ui";

export function ChangePasswordCard() {
  const queryClient = useQueryClient();
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [confirm, setConfirm] = useState("");
  const [mismatch, setMismatch] = useState(false);

  const change = useMutation({
    mutationFn: () =>
      api<void>("/auth/change-password", {
        method: "POST",
        body: { current_password: current, new_password: next },
      }),
    onSuccess: () => {
      setCurrent("");
      setNext("");
      setConfirm("");
      queryClient.invalidateQueries({ queryKey: ["sessions"] });
    },
  });

  function submit(event: FormEvent) {
    event.preventDefault();
    setMismatch(next !== confirm);
    if (next === confirm) change.mutate();
  }

  return (
    <Card
      title="Change password"
      description="Changing the password signs out every other device using this account."
    >
      <form onSubmit={submit} className="max-w-md space-y-4" noValidate>
        {change.isSuccess && <Alert tone="success">Password changed. Other sessions were signed out.</Alert>}
        {change.isError && <Alert tone="error">{errorMessage(change.error)}</Alert>}
        <Field label="Current password" htmlFor="current-password">
          <Input
            id="current-password"
            type="password"
            autoComplete="current-password"
            value={current}
            onChange={(e) => setCurrent(e.target.value)}
          />
        </Field>
        <Field label="New password" htmlFor="new-password" hint="At least 12 characters.">
          <Input
            id="new-password"
            type="password"
            autoComplete="new-password"
            value={next}
            onChange={(e) => setNext(e.target.value)}
          />
        </Field>
        <Field
          label="Confirm new password"
          htmlFor="confirm-new-password"
          error={mismatch ? "The passwords do not match." : null}
        >
          <Input
            id="confirm-new-password"
            type="password"
            autoComplete="new-password"
            value={confirm}
            onChange={(e) => setConfirm(e.target.value)}
          />
        </Field>
        <Button type="submit" loading={change.isPending} disabled={!current || !next}>
          Change password
        </Button>
      </form>
    </Card>
  );
}

export function SessionsCard({ shared = false }: { shared?: boolean }) {
  const queryClient = useQueryClient();
  const sessions = useQuery({
    queryKey: ["sessions"],
    queryFn: () => api<SessionOut[]>("/auth/sessions"),
  });
  const revoke = useMutation({
    mutationFn: (id: string) => api<void>(`/auth/sessions/${id}`, { method: "DELETE" }),
    onSettled: () => queryClient.invalidateQueries({ queryKey: ["sessions"] }),
  });

  return (
    <Card
      title="Signed-in devices"
      description={
        shared
          ? "This account is shared by your committee. Sign out any device you do not recognise, then change the password."
          : "Sign out any device you do not recognise."
      }
    >
      {sessions.isPending ? (
        <Loading />
      ) : sessions.isError ? (
        <Alert tone="error">{errorMessage(sessions.error)}</Alert>
      ) : (
        <ul className="divide-y divide-neutral-100">
          {sessions.data.map((s) => (
            <li key={s.id} className="flex flex-wrap items-center justify-between gap-3 py-3">
              <div>
                <p className="text-sm font-medium text-neutral-900">
                  {s.device ?? "Unknown device"}{" "}
                  {s.is_current && <Badge tone="green">This device</Badge>}
                </p>
                <p className="text-xs text-neutral-600">
                  Signed in {formatDateTime(s.created_at)} · active {formatRelative(s.last_seen_at)}
                </p>
              </div>
              {!s.is_current && (
                <Button
                  variant="secondary"
                  onClick={() => revoke.mutate(s.id)}
                  loading={revoke.isPending && revoke.variables === s.id}
                >
                  Sign out
                </Button>
              )}
            </li>
          ))}
        </ul>
      )}
    </Card>
  );
}

export function TwoFactorCard() {
  const queryClient = useQueryClient();
  const me = useMe();
  const [password, setPassword] = useState("");
  const [code, setCode] = useState("");
  const [setup, setSetup] = useState<{ secret: string; qr: string } | null>(null);

  const refreshMe = () => queryClient.invalidateQueries({ queryKey: ["me"] });
  const start = useMutation({
    mutationFn: () => api<{ secret: string; otpauth_uri: string }>("/auth/totp/setup", { method: "POST", body: { current_password: password } }),
    onSuccess: async (data) => {
      const qr = await QRCode.toDataURL(data.otpauth_uri, { margin: 1, width: 200 });
      setSetup({ secret: data.secret, qr });
      setPassword("");
    },
  });
  const confirm = useMutation({
    mutationFn: () => api<void>("/auth/totp/confirm", { method: "POST", body: { code } }),
    onSuccess: () => {
      setSetup(null);
      setCode("");
      refreshMe();
    },
  });
  const disable = useMutation({
    mutationFn: () => api<void>("/auth/totp/disable", { method: "POST", body: { current_password: password, code } }),
    onSuccess: () => {
      setPassword("");
      setCode("");
      refreshMe();
    },
  });

  if (!me.data) return null;
  const { totp_enabled: enabled, totp_required: required } = me.data;
  const error = start.error ?? confirm.error ?? disable.error;

  return (
    <Card
      title="Two-factor sign-in"
      description="Sign-in also asks for a code from an authenticator app (Google Authenticator, Microsoft Authenticator, Aegis…)."
      actions={<Badge tone={enabled ? "green" : required ? "red" : "gray"}>{enabled ? "On" : required ? "Required" : "Off"}</Badge>}
    >
      <div className="max-w-md space-y-4">
        {error && <Alert tone="error">{errorMessage(error)}</Alert>}
        {confirm.isSuccess && <Alert tone="success">Two-factor sign-in is on.</Alert>}
        {!enabled && !setup && (
          <>
            {required && <Alert tone="warning">Your role requires two-factor sign-in. Turn it on to continue using the admin area.</Alert>}
            <Field label="Confirm your password to start" htmlFor="tf-password">
              <Input id="tf-password" type="password" autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} />
            </Field>
            <Button onClick={() => start.mutate()} loading={start.isPending} disabled={!password}>
              Set up two-factor sign-in
            </Button>
          </>
        )}
        {!enabled && setup && (
          <>
            <p className="text-sm text-neutral-700">1. Scan this QR code with your authenticator app (or enter the key by hand).</p>
            {/* eslint-disable-next-line @next/next/no-img-element -- generated data URL */}
            <img src={setup.qr} alt="QR code for your authenticator app" width={200} height={200} className="rounded-md ring-1 ring-neutral-300/70" />
            <p className="font-mono text-sm break-all text-neutral-700">{setup.secret.match(/.{1,4}/g)?.join(" ")}</p>
            <Field label="2. Enter the 6-digit code it shows" htmlFor="tf-code">
              <Input id="tf-code" inputMode="numeric" autoComplete="one-time-code" maxLength={8} className="font-mono tracking-widest" value={code} onChange={(e) => setCode(e.target.value.replace(/\D/g, ""))} />
            </Field>
            <Button onClick={() => confirm.mutate()} loading={confirm.isPending} disabled={code.length < 6}>
              Turn on
            </Button>
          </>
        )}
        {enabled && !required && (
          <>
            <p className="text-sm text-neutral-600">To turn it off, confirm your password and a current code.</p>
            <Field label="Password" htmlFor="tf-off-password">
              <Input id="tf-off-password" type="password" autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} />
            </Field>
            <Field label="Code" htmlFor="tf-off-code">
              <Input id="tf-off-code" inputMode="numeric" maxLength={8} className="font-mono" value={code} onChange={(e) => setCode(e.target.value.replace(/\D/g, ""))} />
            </Field>
            <Button variant="secondary" onClick={() => disable.mutate()} loading={disable.isPending} disabled={!password || code.length < 6}>
              Turn off
            </Button>
          </>
        )}
        {enabled && required && <p className="text-sm text-neutral-600">Lost your phone? Another administrator can reset it with the command-line tool.</p>}
      </div>
    </Card>
  );
}
